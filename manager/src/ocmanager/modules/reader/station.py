"""Card station: write cards onto the card on the reader — fast and safe.

Rules that make it straightforward:
- Never format unless asked ("Erase card"). A user card is CREATED next to
  other applications, or UPDATED in place when the site's application is
  already there with our keys.
- Every write names the card UID it was planned for; a different card on the
  reader is refused.
- Real-world cases are explicit choices, never surprises: the card belongs to
  someone else (their credential is retired), the person already has another
  card (replace = old card blacklisted), an admin application on a user card
  (warning; the card would stop opening doors).
- Database changes (credentials, lock states, sequence) are rolled back when
  the write fails.
- All steps run in one reader session; the card is read back afterwards.
"""

from __future__ import annotations

import time

from fastapi import HTTPException

from ...core.tenancy import TenantContext
from ...protocol import encoder as E
from ...protocol.card import FILE1_SIZE
from ...protocol.commissioning import AID as COMMISSIONING_AID
from ..cards import service as J
from ..locks.models import Lock
from ..people import service as P
from ..people.models import Person
from ..sites import service as S
from ..sites.models import Site
from ..sharing import service as SH
from . import service as R

ADMIN_KINDS = ("maintenance", "blacklist", "decommission", "reassign")


def _app(card: dict, aid: str) -> dict | None:
    return next((a for a in card.get("apps", []) if a["aid"] == aid), None)


def _readable(app: dict | None) -> bool:
    return app is not None and not any("other keys" in p for p in app["problems"])


def user_apps(card: dict) -> list[dict]:
    return [a for a in card.get("apps", []) if a["kind"] == "user"]


# ------------------------------------------------------------------ who can get a card

def _utc(dt):
    from datetime import timezone
    return None if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))


def writable_people(ctx: TenantContext, site: Site, q: str = "", limit: int = 60) -> list[dict]:
    """Everyone a card can be written for, most urgent first:
    needs a new card > no card yet > not written yet > changed since written > written."""
    rows = []
    now = time.time()
    for p in P.list_people(ctx, site, q):
        c = p.active_credential
        changed = max([_utc(p.updated_at)] + [_utc(r.updated_at) for r in p.roles])
        expired = p.valid_until is not None and P.unix(p.valid_until) < now
        if c is None:
            lost = any(x.status == "blacklisted" for x in p.credentials)
            st = ("needs a new card", "bad", 0) if lost else ("no card yet", "warn", 1)
        elif c.last_written_at is None:
            st = ("card not written yet", "warn", 2)
        elif changed and changed > _utc(c.last_written_at):
            st = ("changed since written", "warn", 3)
        else:
            st = ("card written " + _utc(c.last_written_at).strftime("%Y-%m-%d"), "ok", 5)
        if expired:
            st = ("validity ended", "", 6)
        rows.append({"person": p, "credential": c, "status": st[0], "tone": st[1], "prio": st[2]})
    rows.sort(key=lambda r: (r["prio"], r["person"].name.lower()))
    return rows[:limit]


# ------------------------------------------------------------------ planning

def plan_user(ctx: TenantContext, site: Site, person: Person, card: dict) -> dict:
    """What writing `person` onto this card will do — shown before the write."""
    plan = {"site": site, "person": person, "uid": card["uid"], "mode": None, "blocked": None,
            "notes": [], "warnings": [], "needs_replace": False, "displaced": None,
            "credential": person.active_credential}
    app = _app(card, site.aid)
    sc = SH.site_cards(ctx, site)
    plan["card_mode"] = sc
    if app is None:
        plan["mode"] = "create"
        others = [a["aid"] for a in card["apps"]]
        how = ("creates the site application" if sc.mode == "open" else
               f"creates the site application in shared-card slot {sc.slot} (DAM, granted by {sc.owner_label}, "
               f"quota {sc.quota_blocks} × 32 bytes) — needs a card prepared for shared use")
        plan["notes"].append(how + (f" — the other applications ({', '.join(others)}) stay" if others else ""))
    elif _readable(app):
        plan["mode"] = "update"
        plan["notes"].append("updates the card in place (keys and other applications stay)")
        on_card = app.get("credential")
        if on_card is not None and on_card.person_id != person.id:
            plan["displaced"] = on_card
            plan["warnings"].append(f"this card belongs to {on_card.person.name} (credential {on_card.number}) — "
                                    f"it becomes {person.name}'s card and credential {on_card.number} is retired")
    else:
        plan["blocked"] = ("the card holds this site's application written with other keys — erase the card first "
                           "(Card tools)")
    cred = person.active_credential
    if cred is None:
        plan["notes"].append(f"a new credential number is assigned ({P.next_credential_number(ctx, site)})")
    elif cred.card_uid and cred.card_uid != card["uid"]:
        plan["needs_replace"] = True
        plan["warnings"].append(f"{person.name} already has card {cred.number} on another card (UID {cred.card_uid}). "
                                "Replace it: the old card is blacklisted and this card gets a new credential")
    if person.valid_until is not None and P.unix(person.valid_until) < time.time():
        plan["warnings"].append(f"{person.name}'s validity has ended — the card will be expired")
    if _app(card, site.admin_aid):
        plan["warnings"].append("the card also holds this site's ADMIN application — it will not open doors until "
                                "that is removed (Card tools)")
    try:
        _f0, _f1, entries = _encode_preview(person, cred)
        plan["entries"] = entries
    except HTTPException as e:
        plan["blocked"] = str(e.detail)
    return plan


def _encode_preview(person, cred):
    from ...protocol import card as C
    entries = P.card_entries(person)
    f0, f1 = C.encode_card(cred.number if cred else 0, entries, P.unix(person.valid_until), 0)
    return f0, f1, entries


def plan_admin(ctx: TenantContext, site: Site, card: dict) -> list[str]:
    """Warnings for putting an admin / lock card onto this card."""
    w = []
    for a in user_apps(card):
        who = a.get("person").name if a.get("person") else "a user"
        w.append(f"this card is {who}'s user card ({a['aid']}) — with an admin or commissioning application it opens no door "
                 "until that application is removed again. A separate card is better.")
    return w


# ------------------------------------------------------------------ writing

def _fresh_card(ctx: TenantContext, expected_uid: str) -> dict:
    card = R.inspect(ctx)
    if not card.get("present"):
        raise HTTPException(409, "no card on the reader")
    if card["uid"] != expected_uid:
        raise HTTPException(409, f"a different card is on the reader now ({card['uid']}, planned for "
                                 f"{expected_uid}) — nothing was written")
    return card


def _run(ctx: TenantContext, site: Site, job, steps, sp) -> tuple[bool, list[dict]]:
    ok, results = R.execute(R.get_reader(ctx), steps)
    if not ok:
        sp.rollback()
        failed = next(r for r in results if not r["ok"])
        ctx.audit("card.failed", f"site {site.aid}", kind=job.kind, step=failed["desc"])
    return ok, results


def write_user(ctx: TenantContext, site: Site, person: Person, uid: str, replace: bool = False) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    plan = plan_user(ctx, site, person, card)
    if plan["blocked"]:
        raise HTTPException(409, plan["blocked"])
    if plan["needs_replace"] and not replace:
        raise HTTPException(409, "confirm replacing the person's other card first")
    sp = ctx.db.begin_nested()
    cred = person.active_credential
    if plan["needs_replace"]:
        P.set_status(ctx, site, cred, "blacklisted", f"replaced by a new card ({uid})")
        cred = None
    if plan["displaced"] is not None and plan["displaced"].status == "active":
        P.set_status(ctx, site, plan["displaced"], "retired", f"card {uid} reused for {person.name}")
    if cred is None:
        P.add_credential(ctx, site, person)
        ctx.db.flush()
        ctx.db.refresh(person)
    job = J.issue_user_card(ctx, site, person)
    keys = S.load_keys(ctx, site)
    k0, k1 = E.card_keys(bytes.fromhex(uid), site.aid, keys.issuer_master, keys.read_master)
    f0, f1 = bytes.fromhex(job.payload["file0"]), bytes.fromhex(job.payload["file1"])
    if plan["mode"] == "create":
        grant = SH.site_grant(ctx, site)
        first = E.create_app_step(site.aid) if grant is None else \
            E.dam_create_step(site.aid, int(grant["dam_slot"]), grant)
        steps = [first] + E.user_app_steps(site.aid, f0, f1, k0, k1, keys.uid_key.hex().upper())
    else:
        steps = E.user_update_steps(site.aid, f0, f1 + bytes(FILE1_SIZE - len(f1)), k0, k1)
    ok, results = _run(ctx, site, job, steps, sp)
    if ok:
        J.mark_written(ctx, site, job, uid, f"station: {plan['mode']}")
        sp.commit()
    msg = f"{person.name}'s card written and verified ({plan['mode']})" if ok else \
        "Writing failed — nothing was changed in the manager"
    if not ok and results and not results[0]["ok"] and "DELEGATED" in results[0]["desc"]:
        msg = ("Shared-card slot refused — this card is not prepared for shared use by "
               f"{plan['card_mode'].owner_label}, the slot is already used on this card, or the card is not "
               "a DESFire EV2/EV3. Nothing was changed.")
    return {"ok": ok, "results": results, "message": msg}


def prepare_card(ctx: TenantContext, uid: str) -> dict:
    """Card owner: set the DAM keys on this card, once — then sites can create their
    applications in the slots the owner granted (and nobody else can)."""
    ctx.require("members.manage")
    _fresh_card(ctx, uid)
    want = SH.card_key_steps_values(ctx)
    reader = R.get_reader(ctx)
    ok, results = R.execute(reader, E.dam_key_steps(want))
    if not ok:      # already set? the card keeps DAM keys (stored with parity bits) — set again over them
        from ...protocol.dam import stored_2tdea
        again = {no: k for (no, k), r in zip(sorted(want.items()), results) if not r["ok"]}
        ok2, res2 = R.execute(reader, E.dam_key_steps(again, old={no: stored_2tdea(k) for no, k in again.items()}))
        if ok2:
            results = [r if r["ok"] else {**r, "ok": True, "desc": r["desc"] + " (was already set)"}
                       for r in results]
            ok = True
    ctx.audit("sharing.prepare", f"card {uid}", ok=ok)
    return {"ok": ok, "results": results,
            "message": ("Card prepared for shared use — your sites and partners can now add their applications "
                        "in the slots you granted" if ok else
                        "Could not prepare the card — it is prepared by another card owner, its card master key "
                        "is not the factory key, or it is not a DESFire EV2/EV3")}


def write_admin(ctx: TenantContext, site: Site, uid: str, kind: str, lock: Lock | None = None,
                door: int | None = None, valid_days: float = 2, allow_on_user_card: bool = False) -> dict:
    ctx.require("bundles.issue")
    if kind in ("commissioning", "decommission", "reassign"):
        ctx.require("locks.manage")
    card = _fresh_card(ctx, uid)
    if plan_admin(ctx, site, card) and not allow_on_user_card:
        raise HTTPException(409, "this card is a user card — tick “put it on this user card anyway”, or use a "
                                 "separate card for admin cards")
    sp = ctx.db.begin_nested()
    if kind in ("maintenance", "blacklist"):
        job = J.issue_maintenance(ctx, site, valid_days, blacklist_only=(kind == "blacklist"))
    else:
        if lock is None:
            raise HTTPException(400, "choose the lock")
        job = J.issue_targeted(ctx, site, lock, kind, door, valid_days)
    if kind == "commissioning":
        steps = E.commissioning_card_plan(bytes.fromhex(job.payload["bundle"]),
                                          app_exists=COMMISSIONING_AID in card["aids"])
    else:
        keys = S.load_keys(ctx, site)
        app = _app(card, site.admin_aid)
        steps = E.admin_card_plan(site.admin_aid, bytes.fromhex(uid), bytes.fromhex(job.payload["header"]),
                                  bytes.fromhex(job.payload["bundle"]), keys.admin_issuer_master,
                                  keys.admin_read_master, app_exists=_readable(app))
    ok, results = _run(ctx, site, job, steps, sp)
    if ok:
        J.mark_written(ctx, site, job, uid, "station")
        sp.commit()
    label = {"maintenance": "Maintenance card", "blacklist": "Blacklist card", "commissioning": "Commissioning card",
             "decommission": "Decommission card", "reassign": "Reassignment card"}[kind]
    return {"ok": ok, "results": results,
            "message": (f"{label} written and verified — tap it on the lock{'s' if kind in ('maintenance', 'blacklist') else ''}"
                        if ok else "Writing failed — nothing was changed in the manager")}


def remove_app(ctx: TenantContext, uid: str, aid: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if aid not in card["aids"]:
        raise HTTPException(409, f"{aid} is not on this card")
    ok, results = R.execute(R.get_reader(ctx), [E.delete_app_step(aid)])
    ctx.audit("card.remove_app", f"card {uid}", aid=aid, ok=ok)
    return {"ok": ok, "results": results,
            "message": f"Application {aid} removed" if ok else f"Could not remove {aid}"}


def erase(ctx: TenantContext, uid: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    ok, results = R.execute(R.get_reader(ctx), [E.format_step()])
    ctx.audit("card.erase", f"card {uid}", aids=card["aids"], ok=ok)
    return {"ok": ok, "results": results, "message": "Card erased — it is empty now" if ok else "Erase failed"}
