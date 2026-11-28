"""Shared cards: the card owner's keys and grants, and each site's card mode.

Roles
- Card owner (an organisation, i.e. a tenant): hands out the cards. Holds the
  three DAM keys, prepares cards once, and grants each site (its own or a
  partner's) exactly one slot with a memory quota.
- Site: either "open" (creates its application directly — any DESFire, but
  anyone can also erase the card), "dam_owner" (its own organisation is the
  card owner) or "dam_guest" (it got a grant from another organisation).

Nobody ever needs another party's site keys. A grant contains only what the
card checks (part1, EncK, DAMMAC) and the DAM auth key; the DAM MAC/ENC keys
stay with the owner.
"""

from __future__ import annotations

import json
import secrets

from fastapi import HTTPException
from sqlalchemy import select

from ...core.tenancy import TenantContext
from ...protocol import dam as D
from ...protocol.an10922 import aid_wire
from ..sites.models import Site, SiteSecret
from .models import CardOwner, DamGrant, OwnerSecret, SiteCards

GRANT_FORMAT = "opencylinder-dam-grant/1"
KEY_NAMES = {"dam_auth": D.KEY_AUTH, "dam_mac": D.KEY_MAC, "dam_enc": D.KEY_ENC}
RESERVED_AIDS = {"4F434B", "4F4349", "000000"}


# ------------------------------------------------------------ owner keys

def owner(ctx: TenantContext) -> CardOwner | None:
    return ctx.db.scalar(select(CardOwner).where(CardOwner.tenant_id == ctx.tenant.id))


def _aad(ctx, name):
    return f"owner:{ctx.tenant.id}:{name}"


def become_owner(ctx: TenantContext, dev_keys: bool = False) -> CardOwner:
    ctx.require("members.manage")
    if owner(ctx):
        raise HTTPException(409, "this organisation is already a card owner")
    if dev_keys and not ctx.request.app.state.settings.allow_dev_keys:
        raise HTTPException(400, "dev test keys are disabled on this installation")
    vault = ctx.request.app.state.vault
    dev = {"dam_auth": D.DEV_DAM_AUTH_KEY, "dam_mac": D.DEV_DAM_MAC_KEY, "dam_enc": D.DEV_DAM_ENC_KEY}
    for name in KEY_NAMES:
        key = bytes.fromhex(dev[name]) if dev_keys else secrets.token_bytes(16)
        ctx.db.add(OwnerSecret(tenant_id=ctx.tenant.id, name=name, blob=vault.seal(key, _aad(ctx, name))))
    o = CardOwner(tenant_id=ctx.tenant.id, dev_keys=dev_keys)
    ctx.db.add(o)
    ctx.db.flush()
    ctx.audit("sharing.owner", ctx.tenant.slug, dev_keys=dev_keys)
    return o


def owner_keys(ctx: TenantContext) -> dict[str, bytes]:
    vault = ctx.request.app.state.vault
    rows = {r.name: r.blob for r in ctx.db.scalars(select(OwnerSecret).where(OwnerSecret.tenant_id == ctx.tenant.id))}
    if set(rows) != set(KEY_NAMES):
        raise HTTPException(409, "this organisation is not a card owner")
    return {n: vault.open(rows[n], _aad(ctx, n)) for n in KEY_NAMES}


def card_key_steps_values(ctx: TenantContext) -> dict[int, str]:
    k = owner_keys(ctx)
    return {KEY_NAMES[n]: k[n].hex().upper() for n in KEY_NAMES}


# ------------------------------------------------------------ grants

def issue_grant(ctx: TenantContext, label: str, aid: str, quota: int = D.DEFAULT_QUOTA,
                site: Site | None = None) -> DamGrant:
    ctx.require("site.write" if site is not None else "members.manage")   # partners: owners only
    o = owner(ctx)
    if o is None:
        raise HTTPException(409, "become a card owner first")
    aid = aid.strip().upper()
    if len(aid) != 6 or any(c not in "0123456789ABCDEF" for c in aid) or aid in RESERVED_AIDS:
        raise HTTPException(400, "AID must be 6 hex digits (and not a reserved one)")
    if not D.APP_BLOCKS <= quota <= 200:
        raise HTTPException(400, f"quota: {D.APP_BLOCKS} … 200 blocks of 32 bytes")
    if ctx.db.scalar(select(DamGrant).where(DamGrant.tenant_id == ctx.tenant.id, DamGrant.aid == aid)):
        raise HTTPException(409, f"AID {aid} already has a slot on your cards")
    keys = owner_keys(ctx)
    ctx.db.refresh(o, with_for_update=True)
    slot, o.next_slot = o.next_slot, o.next_slot + 1
    payload = D.grant(aid_wire(aid), slot, quota, D.KS1, D.KS2, bytes(16),
                      enc_key=keys["dam_enc"], mac_key=keys["dam_mac"])
    g = DamGrant(tenant_id=ctx.tenant.id, label=label.strip() or aid, aid=aid, slot=slot, quota_blocks=quota,
                 site_id=site.id if site else None, created_by=ctx.operator.username, payload=payload)
    ctx.db.add(g)
    ctx.db.flush()
    ctx.audit("sharing.grant", f"slot {slot} aid {aid}", label=g.label, quota=quota)
    return g


def grant_doc(ctx: TenantContext, g: DamGrant) -> dict:
    """What the receiving site imports. Contains the DAM auth key, not the MAC/ENC keys."""
    return {"format": GRANT_FORMAT, "owner": ctx.tenant.name, "label": g.label, "aid": g.aid,
            "dam_slot": g.slot, "quota_blocks": g.quota_blocks, "ks1": f"{D.KS1:02X}", "ks2": f"{D.KS2:02X}",
            "initial_key": "00" * 16, "dam_auth_key": owner_keys(ctx)["dam_auth"].hex().upper(), **g.payload}


def grants(ctx: TenantContext) -> list[DamGrant]:
    return list(ctx.db.scalars(select(DamGrant).where(DamGrant.tenant_id == ctx.tenant.id).order_by(DamGrant.slot)))


def parse_grant(text: str) -> dict:
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise HTTPException(400, "the grant is not valid JSON — paste the whole grant file") from e
    need = {"aid", "dam_slot", "quota_blocks", "ks1", "ks2", "dam_auth_key", "enck", "dammac"}
    missing = need - set(doc)
    if missing:
        raise HTTPException(400, f"grant is missing {sorted(missing)}")
    if (doc["ks1"].upper(), doc["ks2"].upper()) != (f"{D.KS1:02X}", f"{D.KS2:02X}"):
        raise HTTPException(400, "grant has key settings an OpenCylinder application cannot use")
    if int(doc["quota_blocks"]) < D.APP_BLOCKS:
        raise HTTPException(400, f"quota too small: an OpenCylinder application needs {D.APP_BLOCKS} blocks")
    return doc


# ------------------------------------------------------------ site card mode

def site_cards(ctx: TenantContext, site: Site) -> SiteCards:
    sc = ctx.db.get(SiteCards, site.id)
    return sc or SiteCards(site_id=site.id, mode="open")


def set_mode(ctx: TenantContext, site: Site, mode: str, grant_text: str = "", quota: int = D.DEFAULT_QUOTA):
    ctx.require("site.write")
    sc = ctx.db.get(SiteCards, site.id)
    if sc is None:
        sc = SiteCards(site_id=site.id)
        ctx.db.add(sc)
    vault = ctx.request.app.state.vault
    if mode == "open":
        sc.mode, sc.slot, sc.quota_blocks, sc.owner_label = "open", None, None, ""
    elif mode == "dam_owner":
        if owner(ctx) is None:
            raise HTTPException(409, "your organisation is not a card owner — set that up under Shared cards, "
                                     "or import a grant from the organisation that hands out the cards")
        g = ctx.db.scalar(select(DamGrant).where(DamGrant.tenant_id == ctx.tenant.id, DamGrant.aid == site.aid))
        if g is None:
            g = issue_grant(ctx, site.name, site.aid, quota, site)
        doc = grant_doc(ctx, g)
        sc.mode, sc.slot, sc.quota_blocks, sc.owner_label = "dam_owner", g.slot, g.quota_blocks, ctx.tenant.name
        _store_grant(ctx, site, vault, doc)
    elif mode == "dam_guest":
        doc = parse_grant(grant_text)
        if doc["aid"].upper() != site.aid:
            raise HTTPException(400, f"this grant is for application {doc['aid']}, but this site is {site.aid}")
        sc.mode, sc.slot, sc.quota_blocks = "dam_guest", int(doc["dam_slot"]), int(doc["quota_blocks"])
        sc.owner_label = str(doc.get("owner") or "another organisation")
        _store_grant(ctx, site, vault, doc)
    else:
        raise HTTPException(400, f"unknown card mode {mode}")
    ctx.db.flush()
    ctx.audit("sharing.mode", f"site {site.aid}", mode=sc.mode, slot=sc.slot, owner=sc.owner_label)
    return sc


def _store_grant(ctx, site, vault, doc):
    row = ctx.db.scalar(select(SiteSecret).where(SiteSecret.site_id == site.id, SiteSecret.name == "dam_grant"))
    blob = vault.seal(json.dumps(doc).encode(), f"site:{site.id}:dam_grant")
    if row:
        row.blob = blob
    else:
        ctx.db.add(SiteSecret(site_id=site.id, name="dam_grant", blob=blob))


def site_grant(ctx: TenantContext, site: Site) -> dict | None:
    """The grant a DAM site writes with (None for open sites)."""
    if site_cards(ctx, site).mode == "open":
        return None
    row = ctx.db.scalar(select(SiteSecret).where(SiteSecret.site_id == site.id, SiteSecret.name == "dam_grant"))
    if row is None:
        raise HTTPException(409, "this site uses shared cards but has no grant — set it up again")
    return json.loads(ctx.request.app.state.vault.open(row.blob, f"site:{site.id}:dam_grant"))


# ------------------------------------------------------------ AIDs

def random_aid(ctx: TenantContext, avoid: set[str] | None = None) -> str:
    """A random application number: not starting with F (NXP / reserved), not taken here."""
    taken = {s.aid for s in ctx.db.scalars(select(Site))} | {s.admin_aid for s in ctx.db.scalars(select(Site))}
    taken |= RESERVED_AIDS | (avoid or set())
    while True:
        aid = secrets.token_hex(3).upper()
        if aid[0] not in "F0" and aid not in taken:
            return aid
