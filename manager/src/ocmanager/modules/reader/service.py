"""Card inspector: read the card on the reader and explain what it holds.

Works for every application this tenant can decode:
- user application of one of its sites   -> holder, rights, expiry, up to date?, doors it opens now
- admin application of one of its sites  -> maintenance / targeted bundle, signature, staleness
- commissioning card (4F434B)            -> which lock, which site, signature
- identify card (4F4349)                 -> the lock that wrote it
Anything else is listed as a foreign application (other sites, other systems).
"""

from __future__ import annotations

import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from ...core.tenancy import TenantContext
from ...protocol import bundle as B
from ...protocol import card as C
from ...protocol import encoder as E
from ...protocol import holder as H
from ...protocol import inspect as I
from ...protocol.commissioning import AID as COMMISSIONING_AID
from ...protocol.decision import OPEN, LockModel
from ..locks.models import Lock
from ..people import service as P
from ..people.models import Credential
from ..sites import service as S
from ..sites.models import Site


class ReaderBusy(Exception):
    pass


# One Proxmark3, many browser tabs / requests — and maybe several manager processes on one
# PC (e.g. a bench instance next to the real one): never run two client sessions at once.
PM3_LOCK = threading.Lock()
LOCK_FILE = Path(tempfile.gettempdir()) / "opencylinder-pm3.lock"


@contextmanager
def _pm3_exclusive(blocking: bool, timeout: float = 120):
    """Thread lock + an flock on a shared file (other processes)."""
    if not PM3_LOCK.acquire(blocking=blocking, timeout=timeout if blocking else -1):
        raise ReaderBusy()
    f = None
    try:
        try:
            import fcntl
            f = open(LOCK_FILE, "a+")
            deadline = time.monotonic() + (timeout if blocking else 0)
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ReaderBusy() from None
                    time.sleep(0.1)
        except ImportError:          # Windows: thread lock only
            pass
        yield
    finally:
        if f is not None:
            f.close()                # releases the flock
        PM3_LOCK.release()


class Pm3Reader:
    """The Proxmark3 attached to this machine."""

    def __init__(self, path: str, port: str | None = None):
        self.path, self.port = path, port

    def batch(self, cmds: list[str]) -> list[str]:
        try:
            with _pm3_exclusive(blocking=True):
                return E.run_pm3_batch(self.path, self.port, cmds)
        except ReaderBusy:
            raise HTTPException(503, "the reader is busy (another manager or tab is using it) — try again") from None

    def presence(self) -> str | None:
        """UID of the card in the field (cheap; skipped while a read/write runs)."""
        with _pm3_exclusive(blocking=False):
            uid, rnd = E.read_uid(E.run_pm3(self.path, self.port, "hf 14a info", timeout=20))
            return E.RANDOM if rnd else uid


def presence(ctx: TenantContext) -> dict:
    reader = get_reader(ctx)
    try:
        if hasattr(reader, "presence"):
            uid = reader.presence()
        else:
            uid, rnd = E.read_uid(reader.batch(["hf 14a info"])[0])
            uid = E.RANDOM if rnd else uid
    except ReaderBusy:
        return {"busy": True}
    return {"busy": False, "uid": uid}


def execute(reader, steps) -> tuple[bool, list[dict]]:
    """All steps in ONE client session; each step's output checked on its own."""
    outs = reader.batch([s.cmd for s in steps])
    results = [{"desc": s.desc, "ok": E.step_ok(s, o), "out": "\n".join(
        ln for ln in o.splitlines() if ln.startswith("[") and "Session log" not in ln)[-1500:]}
        for s, o in zip(steps, outs)]
    return all(r["ok"] for r in results), results


_BROKER_LOCK = threading.Lock()


def broker(app):
    """The encoder-agent broker of this manager process (agent.py)."""
    from .agent import Broker
    with _BROKER_LOCK:
        if getattr(app.state, "agent_broker", None) is None:
            app.state.agent_broker = Broker()
        return app.state.agent_broker


def reader_kind(ctx: TenantContext) -> tuple[str, str] | None:
    """Which reader the card station of THIS operator uses: ("agent", name) | ("local", path) | None."""
    app = ctx.request.app
    if getattr(app.state, "card_reader", None) is not None:
        return ("local", "test reader")
    name = broker(app).online(ctx.operator.id)
    if name:
        return ("agent", name)
    if app.state.settings.card_driver:
        return ("driver", app.state.settings.card_driver)
    if app.state.settings.pm3_path:
        return ("local", app.state.settings.pm3_path)
    return None


def get_reader(ctx: TenantContext):
    app = ctx.request.app
    if getattr(app.state, "card_reader", None) is not None:      # tests inject a fake reader
        return app.state.card_reader
    kind = reader_kind(ctx)
    if kind and kind[0] == "agent":
        from .agent import RemoteReader
        return RemoteReader(broker(app), ctx.operator.id, kind[1])
    st = app.state.settings
    if st.card_driver:
        from .driver import DriverReader, load_driver
        with _BROKER_LOCK:
            if getattr(app.state, "card_driver_reader", None) is None:
                app.state.card_driver_reader = DriverReader(load_driver(st.card_driver, st))
        return app.state.card_driver_reader
    if not st.pm3_path:
        raise HTTPException(400, "no reader: no Proxmark3 on this machine and no encoder agent connected for you "
                                 "(start it on your encoder PC: python3 manager/agent.py --server … --token …)")
    return Pm3Reader(st.pm3_path, st.pm3_port)


def _ts(v: int | None):
    return None if not v else datetime.fromtimestamp(v, timezone.utc)


def _card_type(info: str) -> str:
    for line in info.splitlines():
        if "DESFire" in line or "MIFARE" in line:
            return line.split("]", 1)[-1].strip()
    return ""


def inspect(ctx: TenantContext) -> dict:
    reader = get_reader(ctx)
    info, aids_out, des_out = (list(reader.batch(["hf 14a info", "hf mfdes getaids --no-auth", "hf mfdes info"])) + [""] * 3)[:3]
    uid_hex, random_uid = E.read_uid(info)
    if not uid_hex:
        return {"present": False, "hint": "No DESFire card on the reader."}
    random_id = uid_hex if random_uid else None
    factory_out = (list(reader.batch([f"hf mfdes auth {H.FACTORY_AUTH}"])) + [""])[0]
    factory_ok = bool(factory_out) and not E.looks_failed(factory_out)
    aids = E.parse_aids(aids_out)
    now = int(time.time())
    sites = list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id)))
    by_user = {s.aid: s for s in sites}
    by_admin = {s.admin_aid: s for s in sites}
    if random_uid:
        uid_hex = _real_uid(ctx, reader, aids, by_user, factory_ok)
    uid = bytes.fromhex(uid_hex) if uid_hex else None

    # one batch with every read we can do on this card
    plan: list[tuple[str, str, Site | None, list[str]]] = []
    for aid in aids:
        if aid in (by_user if uid else {}):
            s = by_user[aid]
            k = _keys(ctx, s)
            if k:
                _, k1 = E.card_keys(uid, aid, k.issuer_master, k.read_master)
                plan.append(("user", aid, s, [E.read_cmd(aid, 0, 1, k1), E.read_cmd(aid, 1, 1, k1)]))
            else:
                plan.append(("user", aid, s, []))
        elif aid in (by_admin if uid else {}):
            s = by_admin[aid]
            k = _keys(ctx, s)
            if k:
                _, k1 = E.card_keys(uid, aid, k.admin_issuer_master, k.admin_read_master)
                plan.append(("admin", aid, s, [E.read_cmd(aid, 0, 1, k1), E.read_cmd(aid, 1, 1, k1)]))
            else:
                plan.append(("admin", aid, s, []))
        elif aid == COMMISSIONING_AID:
            plan.append(("commissioning", aid, None, [E.read_cmd(aid, 0)]))
        elif aid == I.IDENTIFY_AID:
            plan.append(("identify", aid, None, [E.read_cmd(aid, 0)]))
        elif aid == H.INFO_AID:
            plan.append(("info", aid, None, [E.read_cmd(aid, 0)]))
        else:
            plan.append(("foreign", aid, None, []))
    # every read + the file list of every application, in one reader session
    cmds = [c for p in plan for c in p[3] + [E.lsfiles_cmd(p[1])]]
    outs = iter(list(reader.batch(cmds) if cmds else []) + [""] * len(cmds))   # tolerate short answers

    apps = []
    for kind, aid, site, cs in plan:
        res = [next(outs) for _ in cs]
        files = E.parse_lsfiles(next(outs))
        app = {"kind": kind, "aid": aid, "site": site, "problems": [], "files": files,
               "raw": [(f"file {i:02X}", bytes.fromhex(E.data_hex(o))) for i, o in enumerate(res)
                       if not E.looks_failed(o)]}
        if cs and any(E.looks_failed(o) for o in res):
            app["problems"].append("could not read it with this site's keys — the card was written with other "
                                   "keys (another installation, older dev keys) or was changed")
            apps.append(app)
            continue
        data = [bytes.fromhex(E.data_hex(o)) for o in res]
        if kind in ("user", "admin") and data and len(data[0]) < 16:
            app["problems"].append("read incomplete (card moved, or the reader was busy) — read again")
            apps.append(app)
            continue
        try:
            if kind == "user" and data:
                app.update(_user(ctx, site, uid_hex, data[0], data[1], now))
            elif kind == "admin" and data:
                app.update(_admin(ctx, site, data[0], data[1], now))
            elif kind == "commissioning":
                app.update(_commissioning(ctx, sites, data[0], now))
            elif kind == "identify":
                app.update(_identify(ctx, sites, data[0]))
            elif kind == "info":
                app["info"] = H.parse_info(data[0])
                if app["info"] is None:
                    app["problems"].append("unreadable OpenCylinder card info")
            elif kind in ("user", "admin"):
                app["problems"].append("this site has no keys in the manager")
        except Exception as e:  # noqa: BLE001 — one odd application must not break the whole read
            app["problems"].append(f"could not decode this application ({e}) — read again")
        apps.append(app)

    # A lock looks for admin / commissioning applications FIRST: a user card that also carries
    # one of them opens no door (bench: "admin application found" / "commissioning card ignored").
    for app in apps:
        if app["kind"] != "user" or app.get("site") is None:
            continue
        blockers = [a for a in aids if a in (app["site"].admin_aid, COMMISSIONING_AID, I.IDENTIFY_AID)]
        if blockers:
            app["blocked_by"] = blockers
            app["opens"] = []
            app["refusal"] = "the card also carries " + " and ".join(blockers)
            app["problems"].insert(0, "opens NO door: the card also carries "
                                   + " and ".join(f"the {_BLOCKER.get(b, 'admin')} application {b}" for b in blockers)
                                   + " — locks treat it as an admin card. Remove it to use the card again.")

    ctx.audit("card.inspect", f"card {uid_hex or 'random ' + random_id}", aids=aids)
    chip = {**E.parse_14a(info), **E.parse_mfdes_info(des_out)}
    info_app = next((a for a in apps if a["kind"] == "info"), None)
    if factory_ok:
        protection = "open"
    elif info_app and info_app.get("info"):
        protection = "pin"
    else:
        protection = "locked"            # card master key not the factory key, no holder PIN info
    rights = dict(chip.get("picc_rights") or [])
    free_create = rights.get("CMK required for create/delete", "NO") == "NO"
    return {"present": True, "uid": uid_hex or E.RANDOM, "uid_known": bool(uid_hex), "random_uid": random_uid,
            "random_id": random_id, "seen_uid": E.RANDOM if random_uid else uid_hex, "type": _card_type(info), "aids": aids, "apps": apps, "now": now,
            "chip": chip, "raw_info": _clean(info) + "\n" + _clean(des_out), "protection": protection,
            "pin_info": info_app.get("info") if info_app else None, "free_create": free_create,
            "owner": {"open": "factory", "pin": "holder", "locked": "other"}[protection]}


def _real_uid(ctx, reader, aids, by_user, factory_ok) -> str | None:
    """The real UID of a random-UID card, without the holder: via key 2 (site UID key) of one of
    OUR applications on it — or the factory card master key of an open card."""
    tries = []
    for aid in aids:
        k = _keys(ctx, by_user[aid]) if aid in by_user else None
        if k:
            tries.append(E.getuid_cmd(f"-n 2 -t aes -k {k.uid_key.hex().upper()}", aid))
    if factory_ok:
        tries.append(E.getuid_cmd(H.FACTORY_AUTH))
    for out in (reader.batch(tries) if tries else []):
        real = E.parse_real_uid(out)
        if real:
            return real
    return None


def real_uid_with_key(reader, card_key: str) -> str | None:
    """The real UID with the card master key (from the holder's PIN)."""
    return E.parse_real_uid((list(reader.batch([E.getuid_cmd(f"-n 0 -t aes -k {card_key}")])) + [""])[0])


_BLOCKER = {COMMISSIONING_AID: "commissioning", I.IDENTIFY_AID: "identify"}


def _clean(out: str) -> str:
    """Reader output for people: drop client noise, keep the data lines."""
    return "\n".join(ln for ln in out.splitlines()
                     if ln.strip() and not any(x in ln for x in ("Session log", "preferences.json", "Hint:")))


def _keys(ctx, site):
    try:
        return S.load_keys(ctx, site)
    except HTTPException:
        return None


def _names(site: Site):
    return {"door": {d.number: d.name for d in site.doors}, "zone": {z.number: z.name for z in site.zones},
            "profile": {p.number: p.name for p in site.profiles}}


def _user(ctx: TenantContext, site: Site, uid_hex: str, f0: bytes, f1: bytes, now: int) -> dict:
    h = I.user_header(f0)
    entries = I.user_entries(f1, h["entry_count"])
    out = {"header": h, "entries": entries, "names": _names(site), "valid_until": _ts(h["valid_until"]),
           "issued_at": _ts(h["issued_at"]), "expired": bool(h["valid_until"]) and h["valid_until"] < now}
    cred = ctx.db.scalar(select(Credential).where(Credential.site_id == site.id,
                                                  Credential.number == h["credential_id"]))
    out["credential"], out["person"] = cred, cred.person if cred else None
    out["uid_matches"] = None if cred is None or not cred.card_uid else cred.card_uid == uid_hex
    problems = []
    if cred is None:
        problems.append(f"credential {h['credential_id']} is not known on this site")
    else:
        if cred.status == "blacklisted":
            problems.append("this card is BLACKLISTED")
        elif cred.status == "retired":
            problems.append("this credential is retired (card should have been returned)")
        if cred.card_uid and cred.card_uid != uid_hex:
            problems.append(f"the manager recorded UID {cred.card_uid} for this credential — this is a "
                            "different card")
        if cred.status == "active":
            try:
                want0, want1, want_entries = P.encode_person(cred.person, issued_at=h["issued_at"])
                if want0 != f0[:16] or want1[:4 * len(want_entries)] != f1[:4 * len(want_entries)] \
                        or h["entry_count"] != len(want_entries):
                    problems.append("out of date: the person's rights or expiry changed since this card was "
                                    "written — issue the card again")
                    out["outdated"] = True
            except HTTPException as e:
                problems.append(str(e.detail))
    # what it opens right now (lock logic on the real bytes)
    black = {c for c, _u in P.blacklist(ctx, site, now)}
    profiles = {p.number: p.as_dict() for p in site.profiles}
    opens = []
    for d in site.doors:
        r, why = LockModel(d.number, set(d.zone_numbers), site.timezone, profiles, black).decide(
            f0[:16], f1 + bytes(max(0, C.FILE1_SIZE - len(f1))), now)
        if r == OPEN:
            opens.append(d)
        elif r != "none" and not out.get("refusal"):
            out["refusal"] = why
    out["opens"], out["problems"] = opens, problems
    return out


def _bundle_checks(ctx, site: Site | None, bundle: dict, now: int) -> list[str]:
    """Problems as text; the same results as flags in bundle["checks"] for the page."""
    problems = []
    checks = bundle["checks"] = {"signature": None, "expired": bundle["valid_until"] < now, "stale": False,
                                 "newest": site.last_sequence if site else None}
    if site is None:
        return ["signed for a site that is not one of yours"]
    pub = S.management_public_key(ctx, site)
    checks["signature"] = bool(pub) and I.verify(bundle["raw"], bytes.fromhex(pub))
    if not checks["signature"]:
        problems.append("signature does NOT match this site's management key — a lock will refuse it")
    if checks["expired"]:
        problems.append("expired — locks refuse it")
    if site.last_sequence and bundle["sequence"] < site.last_sequence:
        checks["stale"] = True
        problems.append(f"older than the newest bundle issued for this site (sequence {site.last_sequence}) — "
                        "locks that saw a newer one ignore its blacklist / profile part")
    return problems


def _lock(ctx, sites, device_id: str | None):
    if not device_id:
        return None
    return ctx.db.scalar(select(Lock).where(Lock.device_id == device_id,
                                            Lock.site_id.in_([s.id for s in sites])))


def _admin(ctx: TenantContext, site: Site, f0: bytes, f1: bytes, now: int) -> dict:
    hdr = I.admin_header(f0)
    b = I.decode_bundle(f1)
    out = {"admin_header": hdr, "bundle": b, "names": _names(site)}
    if b is None:
        out["problems"] = ["admin application holds no valid bundle"]
        return out
    out["problems"] = _bundle_checks(ctx, site, b, now)
    out["lock"] = _lock(ctx, [site], b["target_device"])
    out["valid_until"], out["issued_at"] = _ts(b["valid_until"]), _ts(b["issued_at"])
    out["people"] = _people_by_cred(ctx, site)
    return out


def _people_by_cred(ctx, site):
    return {c.number: c.person.name for c in ctx.db.scalars(select(Credential).where(Credential.site_id == site.id))}


def _commissioning(ctx: TenantContext, sites: list[Site], data: bytes, now: int) -> dict:
    b = I.decode_bundle(data)
    if b is None:
        return {"problems": ["empty commissioning card"], "bundle": None}
    site = next((s for s in sites if s.aid == b["site_aid"]), None)
    out = {"bundle": b, "site": site, "problems": _bundle_checks(ctx, site, b, now),
           "lock": _lock(ctx, sites, b["target_device"]), "valid_until": _ts(b["valid_until"]),
           "issued_at": _ts(b["issued_at"])}
    if site:
        out["names"], out["people"] = _names(site), _people_by_cred(ctx, site)
    return out


def _identify(ctx: TenantContext, sites: list[Site], data: bytes) -> dict:
    rec = I.identify_record(data)
    if rec is None:
        return {"identity": None, "problems": ["empty — tap it on a lock first"]}
    return {"identity": rec, "lock": _lock(ctx, sites, rec["device_id"]),
            "site": next((s for s in sites if s.aid == rec["site_aid"]), None), "problems": []}
