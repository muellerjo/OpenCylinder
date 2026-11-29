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
from ...protocol import holder as H
from ...protocol import inspect as I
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

LOCKED = ("this card is closed by another system: adding an application needs its card master key. "
          "Use another card (or ask that system to open it). OpenCylinder never closes cards this way — see "
          "“Why OpenCylinder does not use DAM” on the Shared cards page.")


HIDDEN = ("the card hides its UID (random UID) and none of your sites is on it yet — it can only be added "
          "with the holder's PIN, and this card has none")


def plan_user(ctx: TenantContext, site: Site, person: Person, card: dict) -> dict:
    """What writing `person` onto this card will do — shown before the write."""
    plan = {"site": site, "person": person, "uid": card["uid"], "mode": None, "blocked": None,
            "notes": [], "warnings": [], "needs_replace": False, "displaced": None,
            "credential": person.active_credential, "protection": card.get("protection"),
            "offer_pin": card.get("protection") == "open", "suggest_pin": SH.suggest_pin(ctx)}
    plan["needs_holder_pin"] = not card.get("uid_known", True)
    if plan["needs_holder_pin"]:
        if card.get("protection") == "pin":
            plan["notes"].append("the card hides its UID (random UID) — the holder's PIN is needed once to add "
                                 "this site")
        else:
            plan["blocked"] = HIDDEN
            return plan
    app = _app(card, site.aid)
    if app is None:
        plan["mode"] = "create"
        others = [a["aid"] for a in card["apps"] if a["kind"] != "info"]
        if card.get("free_create", True):
            plan["notes"].append("adds the site application — no one needs to be asked")
        else:
            plan["blocked"] = LOCKED
        if others:
            plan["notes"].append(f"the other applications on the card ({', '.join(others)}) stay")
    elif _readable(app):
        plan["mode"] = "update"
        plan["notes"].append("updates the card in place (keys and other applications stay)")
        on_card = app.get("credential")
        if on_card is not None and on_card.person_id != person.id:
            plan["displaced"] = on_card
            plan["warnings"].append(f"this card belongs to {on_card.person.name} (credential {on_card.number}) — "
                                    f"it becomes {person.name}'s card and credential {on_card.number} is retired")
    else:
        plan["blocked"] = "the card holds this site's application written with other keys — it cannot be used here"
    if card.get("protection") == "pin":
        plan["notes"].append("the card is protected with its holder's PIN — not needed for this")
    cred = person.active_credential
    if cred is None:
        plan["notes"].append(f"a new credential number is assigned ({P.next_credential_number(ctx, site)})")
    elif cred.card_uid and card.get("uid_known", True) and cred.card_uid != card["uid"]:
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
    if not card.get("free_create", True):
        w.append("this card is closed by another system — admin and lock cards must be cards you can write freely")
    if not card.get("uid_known", True):
        w.append("this card hides its UID (random UID) — use another card for admin and lock cards")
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


def _pin_key(card: dict, secret: str) -> str:
    """The card master key from the holder's PIN (or printed backup code) and the info on the card."""
    info = card.get("pin_info")
    if card.get("protection") != "pin" or info is None:
        raise HTTPException(409, "this card is not protected with a PIN")
    try:
        return H.key_from_secret(info, secret)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


def _new_info(pin: str, backup: bool, room: bool = True) -> tuple[H.Info, str, str | None]:
    """Fresh salt, the card key from the PIN, and (optionally) a new backup code wrapping it."""
    info = H.new_info()
    key = H.derive_key(H.check_pin(pin), info.salt, info.params)
    code = H.new_backup_code() if backup and room else None
    return (H.with_backup(info, key, code) if code else info), key, code


def _protect(ctx, card: dict, pin: str, backup: bool = True) -> tuple[bool, list[dict], str | None]:
    info, key, code = _new_info(pin, backup)
    ok, results = R.execute(R.get_reader(ctx), E.pin_protect_steps(key, H.encode_info(info)))
    ctx.audit("card.pin", f"card {card['uid']}", what="protect", backup_code=bool(code), ok=ok)
    return ok, results, (code if ok else None)


BACKUP_NOTE = (" Write down or print the BACKUP CODE below and give it to the holder — it works instead of the PIN "
               "and is shown only this once.")


def write_user(ctx: TenantContext, site: Site, person: Person, uid: str, replace: bool = False,
               pin: str = "", pin2: str = "", holder_pin: str = "", backup: bool = True) -> dict:
    """pin/pin2: protect an OPEN card with this new PIN afterwards.
    holder_pin: the PIN of a protected random-UID card — reveals its real UID (GetCardUID)."""
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if not card.get("uid_known", True) and card.get("protection") == "pin":
        if not holder_pin:
            raise HTTPException(400, "the card hides its UID — enter the holder's PIN")
        real = R.real_uid_with_key(R.get_reader(ctx), _pin_key(card, holder_pin))
        if not real:
            raise HTTPException(409, "the card did not reveal its UID — wrong PIN?")
        card = {**card, "uid": real, "uid_known": True}
        uid = real
    plan = plan_user(ctx, site, person, card)
    if plan["blocked"]:
        raise HTTPException(409, plan["blocked"])
    if plan["needs_replace"] and not replace:
        raise HTTPException(409, "confirm replacing the person's other card first")
    if pin and card.get("protection") == "open":
        H.check_pin(pin)
        if pin != pin2:
            raise HTTPException(400, "the two PINs differ")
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
    reader = R.get_reader(ctx)
    locked = card.get("protection") != "open"
    ok, results = True, []
    if plan["mode"] == "create":
        ok, results = R.execute(reader, [E.create_app_step(site.aid, free=True)])
        if ok:
            ok, res = R.execute(reader, E.user_app_steps(site.aid, f0, f1, k0, k1, keys.uid_key.hex().upper(),
                                                         locked_card=locked))
            results += res
    else:
        ok, results = R.execute(reader, E.user_update_steps(site.aid, f0, f1 + bytes(FILE1_SIZE - len(f1)), k0, k1))
    protected, code = False, None
    if ok:
        J.mark_written(ctx, site, job, uid, f"station: {plan['mode']}")
        sp.commit()
        msg = f"{person.name}'s card written and verified ({plan['mode']})"
        if pin and card.get("protection") == "open":
            pok, pres, code = _protect(ctx, card, pin, backup)
            results += pres
            protected = pok
            msg += " and protected with the holder's PIN." if pok else \
                " — but protecting it with the PIN FAILED (the card is still open)"
            if code:
                msg += BACKUP_NOTE
    else:
        sp.rollback()
        failed = next((r for r in results if not r["ok"]), {"desc": "?"})
        ctx.audit("card.failed", f"site {site.aid}", kind="user", step=failed["desc"])
        msg = "Writing failed — nothing was changed in the manager"
    return {"ok": ok and (protected or not pin or card.get("protection") != "open"), "results": results, "message": msg,
            "backup_code": code}


# ------------------------------------------------------------------ the holder's PIN

def pin_protect(ctx: TenantContext, uid: str, pin: str, pin2: str, backup: bool = True) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if card.get("protection") != "open":
        raise HTTPException(409, "only an open card can be protected (this one already is)")
    H.check_pin(pin)
    if pin != pin2:
        raise HTTPException(400, "the two PINs differ")
    ok, results, code = _protect(ctx, card, pin, backup)
    msg = "Card protected with the holder's PIN — nobody can erase it without it." if ok else "Protecting the card failed"
    return {"ok": ok, "results": results, "message": msg + (BACKUP_NOTE if code else ""), "backup_code": code}


def pin_remove(ctx: TenantContext, uid: str, pin: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    key = _pin_key(card, pin)
    ok, results = R.execute(R.get_reader(ctx), E.pin_remove_steps(key))
    ctx.audit("card.pin", f"card {uid}", what="remove", ok=ok)
    return {"ok": ok, "results": results,
            "message": "PIN removed — the card is open again (its applications stay)" if ok else
            "Removing the PIN failed — wrong PIN or backup code?"}


def pin_reset(ctx: TenantContext, uid: str, pin: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    key = _pin_key(card, pin)
    ok, results = R.execute(R.get_reader(ctx), E.pin_reset_steps(key))
    ctx.audit("card.pin", f"card {uid}", what="reset", aids=card["aids"], ok=ok)
    return {"ok": ok, "results": results,
            "message": "Card reset — empty, factory key, no PIN" if ok else "Reset failed — wrong PIN or backup code?"}


def pin_change(ctx: TenantContext, uid: str, pin: str, new: str, new2: str, backup: bool = True) -> dict:
    """New PIN (and a new salt). The old backup code stops working; a new one is issued — on cards
    protected before backup codes existed (32-byte info file) there is no room for one."""
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    old_key = _pin_key(card, pin)
    H.check_pin(new)
    if new != new2:
        raise HTTPException(400, "the two new PINs differ")
    room = card["pin_info"].version >= 2
    info, new_key, code = _new_info(new, backup, room)
    data = H.encode_info(info) if room else H.encode_info(info)[:32]
    ok, results = R.execute(R.get_reader(ctx), E.pin_change_steps(old_key, new_key, data))
    ctx.audit("card.pin", f"card {uid}", what="change", backup_code=bool(code and ok), ok=ok)
    msg = "PIN changed." if ok else "Changing the PIN failed — wrong PIN or backup code?"
    if ok and code:
        msg += " The old backup code no longer works." + BACKUP_NOTE
    elif ok and backup and not room:
        msg += " (This card was protected before backup codes existed — reset and protect it again to get one.)"
    return {"ok": ok, "results": results, "message": msg, "backup_code": code if ok else None}


def pin_random_uid(ctx: TenantContext, uid: str, pin: str, confirm: bool) -> dict:
    """The holder hides the card's UID: from now on it answers with a new random ID every time,
    so it cannot be tracked by its UID. IRREVERSIBLE (DESFire SetConfiguration)."""
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if card.get("random_uid"):
        raise HTTPException(409, "random UID is already on")
    if not confirm:
        raise HTTPException(400, "tick that you understand this cannot be undone")
    key = _pin_key(card, pin)
    ok, results = R.execute(R.get_reader(ctx), [E.random_uid_step(f"-n 0 -t aes -k {key}")])
    ctx.audit("card.pin", f"card {uid}", what="random_uid", ok=ok)
    return {"ok": ok, "results": results,
            "message": ("Random UID is on — the card hides its UID from now on (take it off the reader and put it "
                        "back to see)" if ok else "Switching on random UID failed — wrong PIN, or not a DESFire EV1+")}


# ------------------------------------------------------------------ admin / lock cards, tools

def write_admin(ctx: TenantContext, site: Site, uid: str, kind: str, lock: Lock | None = None,
                door: int | None = None, valid_days: float = 2, allow_on_user_card: bool = False) -> dict:
    ctx.require("bundles.issue")
    if kind in ("commissioning", "decommission", "reassign"):
        ctx.require("locks.manage")
    card = _fresh_card(ctx, uid)
    if not card.get("free_create", True):
        raise HTTPException(409, "this card is closed by another system — use a card you can write freely")
    if not card.get("uid_known", True):
        raise HTTPException(409, "this card hides its UID (random UID) — use another card for admin and lock cards")
    if user_apps(card) and not allow_on_user_card:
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
                                          app_exists=COMMISSIONING_AID in card["aids"], free=True)
    else:
        keys = S.load_keys(ctx, site)
        app = _app(card, site.admin_aid)
        steps = E.admin_card_plan(site.admin_aid, bytes.fromhex(uid), bytes.fromhex(job.payload["header"]),
                                  bytes.fromhex(job.payload["bundle"]), keys.admin_issuer_master,
                                  keys.admin_read_master, app_exists=_readable(app), free=True)
    ok, results = _run(ctx, site, job, steps, sp)
    if ok:
        J.mark_written(ctx, site, job, uid, "station")
        sp.commit()
    label = {"maintenance": "Maintenance card", "blacklist": "Blacklist card", "commissioning": "Commissioning card",
             "decommission": "Decommission card", "reassign": "Reassignment card"}[kind]
    return {"ok": ok, "results": results,
            "message": (f"{label} written and verified — tap it on the lock{'s' if kind in ('maintenance', 'blacklist') else ''}"
                        if ok else "Writing failed — nothing was changed in the manager")}


def write_identify(ctx: TenantContext, uid: str, allow_on_user_card: bool = False) -> dict:
    """An (empty) identify card: tap it on a lock, read it here — the lock's identity, ready to register."""
    ctx.require("locks.manage")
    card = _fresh_card(ctx, uid)
    if not card.get("free_create", True):
        raise HTTPException(409, "this card is closed by another system — use a card you can write freely")
    if user_apps(card) and not allow_on_user_card:
        raise HTTPException(409, "this card is a user card — with an identify application it opens no door. "
                                 "Tick “put it on this user card anyway”, or use a separate card")
    ok, results = R.execute(R.get_reader(ctx), E.identify_card_steps(I.IDENTIFY_AID in card["aids"]))
    ctx.audit("card.identify", f"card {uid}", ok=ok)
    return {"ok": ok, "results": results,
            "message": ("Identify card ready — tap it on a lock (any state), then put it back here: the lock's "
                        "identity appears on the left, ready to register" if ok else "Writing failed")}


def register_lock(ctx: TenantContext, site: Site, qr: str, label: str = "") -> dict:
    """Register the lock an identify card came from (the QR text the lock itself wrote)."""
    from ..locks import service as L
    lk = L.register(ctx, site, qr, label)
    return {"ok": True, "results": [], "message": f"Lock {lk.label or lk.device_id} registered on {site.name} — "
                                                  "write its commissioning card on the right (Lock card)"}


def _own_app_key(ctx: TenantContext, card: dict, aid: str) -> str | None:
    """The master key of one of OUR applications on this card (None = not ours)."""
    from sqlalchemy import select
    if aid in (COMMISSIONING_AID, I.IDENTIFY_AID):
        return "00" * 16                       # commissioning / identify cards keep their initial key
    uid = bytes.fromhex(card["uid"])
    for site in ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id)):
        keys = None
        if aid in (site.aid, site.admin_aid):
            keys = S.load_keys(ctx, site)
        if aid == site.aid:
            return E.card_keys(uid, aid, keys.issuer_master, keys.read_master)[0]
        if aid == site.admin_aid:
            return E.card_keys(uid, aid, keys.admin_issuer_master, keys.admin_read_master)[0]
    return None


def remove_app(ctx: TenantContext, uid: str, aid: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if aid not in card["aids"]:
        raise HTTPException(409, f"{aid} is not on this card")
    if aid == H.INFO_AID:
        raise HTTPException(409, "this is the card's PIN information — remove the PIN instead (Card tools)")
    if not card.get("uid_known", True):
        raise HTTPException(409, "the card hides its UID and none of your sites is on it — nothing of yours to remove")
    key = _own_app_key(ctx, card, aid)
    if key is None:
        raise HTTPException(409, f"{aid} belongs to another organisation — only it can remove its application")
    ok, results = R.execute(R.get_reader(ctx), [E.delete_app_step(aid, app_key=key)])
    ctx.audit("card.remove_app", f"card {uid}", aid=aid, ok=ok)
    return {"ok": ok, "results": results,
            "message": f"Application {aid} removed" if ok else f"Could not remove {aid}"}


def erase(ctx: TenantContext, uid: str) -> dict:
    ctx.require("cards.issue")
    card = _fresh_card(ctx, uid)
    if card.get("protection") == "pin":
        raise HTTPException(409, "this card is protected with its holder's PIN — use “Reset card” with the PIN")
    if card.get("protection") != "open":
        raise HTTPException(409, "this card is closed by another system — only that system can erase it")
    ok, results = R.execute(R.get_reader(ctx), [E.format_step()])
    ctx.audit("card.erase", f"card {uid}", aids=card["aids"], ok=ok)
    return {"ok": ok, "results": results, "message": "Card erased — it is empty now" if ok else "Erase failed"}
