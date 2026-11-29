"""Card station: read AND write the card on the reader, in one place.

  GET  /t/{tenant}/reader                 page (prefill: ?site=&person= | ?site=&lock=&kind= | ?site=&kind=maintenance)
  POST /t/{tenant}/reader/read            re-read the card            -> station body
  GET  /t/{tenant}/reader/presence        UID in the field (polling)  -> JSON
  GET  /t/{tenant}/reader/people          person search               -> list
  POST /t/{tenant}/reader/plan-user       what writing a person does  -> station body
  POST /t/{tenant}/reader/write-user      write + verify + read back  -> station body
  POST /t/{tenant}/reader/write-admin     maintenance / lock cards    -> station body
  POST /t/{tenant}/reader/remove-app      delete one application      -> station body
  POST /t/{tenant}/reader/erase           format the card             -> station body
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from ...core.modules import Module, NavItem
from ...core.tenancy import TenantContext, requires
from ...core.web import error_text, form_body, page
from ..locks.models import LOCK_STATES, Lock
from ..people.models import Person
from ..sites.models import Site
from . import service as R
from . import station as ST

ui = APIRouter()
api = APIRouter(tags=["reader"])
READ = requires("site.read")
BASE = "/t/{tenant}/reader"
PREFILL = ("site", "person", "lock", "kind", "door")


def _ready(ctx) -> bool:
    return R.reader_kind(ctx) is not None


def _int(v):
    try:
        return int(v) if v not in (None, "") else None
    except ValueError:
        return None


def _sites(ctx) -> list[Site]:
    return list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id).order_by(Site.name)))


def _render(ctx: TenantContext, *, card=None, error=None, banner=None, plan=None, prefill=None, full=False):
    prefill = {k: v for k, v in (prefill or {}).items() if k in PREFILL and v not in (None, "")}
    sites = _sites(ctx)
    locks = list(ctx.db.scalars(select(Lock).where(Lock.site_id.in_([s.id for s in sites]))
                                .order_by(Lock.site_id, Lock.door_number))) if sites else []
    site_of = {s.id: s for s in sites}
    default_site = None
    if card and card.get("present"):
        default_site = next((a["site"] for a in card["apps"] if a.get("site") is not None), None)
    sel_site = site_of.get(_int(prefill.get("site"))) or default_site or (sites[0] if sites else None)
    # a person to plan for (from ?person=… on the first read, e.g. coming from the person page)
    if plan is None and card and card.get("present") and prefill.get("person") and sel_site:
        p = ctx.db.get(Person, _int(prefill["person"]))
        if p is not None and p.site_id == sel_site.id and ctx.can("cards.issue"):
            plan = ST.plan_user(ctx, sel_site, p, card)
    admin_warnings = ST.plan_admin(ctx, sel_site, card) if card and card.get("present") and sel_site else []
    rows = ST.writable_people(ctx, sel_site) if (card and card.get("present") and sel_site
                                                  and ctx.can("cards.issue")) else []
    from ..sharing import service as SH
    suggest = SH.suggest_pin(ctx)
    tpl = "reader/page.html" if full else "reader/station.html"
    reader = R.reader_kind(ctx)
    return page(ctx.request, tpl, ctx=ctx, ready=_ready(ctx), card=card, error=error, banner=banner, plan=plan,
                prefill=prefill, sites=sites, sel_site=sel_site, locks=locks, site_of=site_of, states=LOCK_STATES,
                admin_warnings=admin_warnings, rows=rows, q="",
                uid=card["uid"] if card and card.get("present") else "", suggest_pin=suggest, reader=reader)


def _station(ctx, fn, f: dict):
    """Run an action, then always show the station with the card as it is NOW."""
    banner, error, plan = None, None, None
    try:
        out = fn()
        if isinstance(out, dict) and "results" in out:
            banner = out
        elif out is not None:
            plan = out
    except Exception as e:  # noqa: BLE001 — shown to the operator
        ctx.db.rollback()
        error = error_text(e) or repr(e)
    try:
        card = R.inspect(ctx)
    except Exception as e:  # noqa: BLE001
        card, error = None, error or error_text(e)
    if plan is not None and card and card.get("present") and card["uid"] != plan["uid"]:
        plan = None
    return _render(ctx, card=card, error=error, banner=banner, plan=plan, prefill=f)


@ui.get(BASE)
def station_page(ctx: TenantContext = Depends(READ)):
    q = ctx.request.query_params
    return _render(ctx, prefill={k: q.get(k) for k in PREFILL}, full=True)


@ui.post(BASE + "/read")
def station_read(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    return _station(ctx, lambda: None, f)


@ui.get(BASE + "/presence")
def station_presence(ctx: TenantContext = Depends(READ)):
    try:
        return R.presence(ctx)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": error_text(e)}, status_code=200)


@ui.get(BASE + "/people")
def station_people(q: str = "", site: int | None = None, uid: str = "", ctx: TenantContext = Depends(READ)):
    s = ctx.site(site) if site else (_sites(ctx) or [None])[0]
    rows = ST.writable_people(ctx, s, q.strip()) if s else []
    return page(ctx.request, "reader/people.html", ctx=ctx, rows=rows, sel_site=s, q=q.strip(), uid=uid.upper())


@ui.post(BASE + "/plan-user")
def station_plan_user(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    def go():
        ctx.require("cards.issue")
        site = ctx.site(_int(f.get("site")))
        card = R.inspect(ctx)
        if not card.get("present"):
            raise ValueError("no card on the reader")
        return ST.plan_user(ctx, site, ctx.get(Person, _int(f.get("person")), site), card)
    return _station(ctx, go, f)


@ui.post(BASE + "/write-user")
def station_write_user(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    def go():
        site = ctx.site(_int(f.get("site")))
        person = ctx.get(Person, _int(f.get("person")), site)
        pin = f.get("pin", "") if f.get("protect") == "pin" else ""
        return ST.write_user(ctx, site, person, f.get("uid", ""), replace=bool(f.get("replace")),
                             pin=pin, pin2=f.get("pin2", ""), holder_pin=f.get("holder_pin", ""),
                             backup=f.get("backup") == "1")
    return _station(ctx, go, {"site": f.get("site")})


@ui.post(BASE + "/write-admin")
def station_write_admin(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    def go():
        kind = f.get("kind", "")
        lock = None
        if kind in ("commissioning", "decommission", "reassign"):
            lock = ctx.db.get(Lock, _int(f.get("lock")))
            if lock is None:
                raise ValueError("choose the lock")
            site = ctx.site(lock.site_id)
        else:
            site = ctx.site(_int(f.get("site")))
        return ST.write_admin(ctx, site, f.get("uid", ""), kind, lock, _int(f.get("door")),
                              float(f.get("valid_days") or 2), allow_on_user_card=f.get("on_user_card") == "1")
    return _station(ctx, go, {k: f.get(k) for k in PREFILL})


@ui.post(BASE + "/write-identify")
def station_write_identify(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    return _station(ctx, lambda: ST.write_identify(ctx, f.get("uid", ""), f.get("on_user_card") == "1"), f)


@ui.post(BASE + "/register-lock")
def station_register_lock(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    def go():
        ctx.require("locks.manage")
        return ST.register_lock(ctx, ctx.site(_int(f.get("site"))), f.get("qr", ""), f.get("label", ""))
    return _station(ctx, go, {"site": f.get("site")})


@ui.post(BASE + "/remove-app")
def station_remove_app(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    return _station(ctx, lambda: ST.remove_app(ctx, f.get("uid", ""), f.get("aid", "")), f)


@ui.post(BASE + "/pin/{action}")
def station_pin(action: str, f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    uid, pin = f.get("uid", ""), f.get("pin", "")
    backup = f.get("backup") == "1"
    fn = {"protect": lambda: ST.pin_protect(ctx, uid, pin, f.get("pin2", ""), backup),
          "remove": lambda: ST.pin_remove(ctx, uid, pin),
          "reset": lambda: ST.pin_reset(ctx, uid, pin),
          "change": lambda: ST.pin_change(ctx, uid, pin, f.get("new", ""), f.get("new2", ""), backup),
          "random-uid": lambda: ST.pin_random_uid(ctx, uid, pin, f.get("confirm") == "1")}.get(action)
    if fn is None:
        return _station(ctx, lambda: (_ for _ in ()).throw(ValueError("unknown action")), {})
    return _station(ctx, fn, {})


@ui.post(BASE + "/erase")
def station_erase(f: dict = Depends(form_body), ctx: TenantContext = Depends(READ)):
    return _station(ctx, lambda: ST.erase(ctx, f.get("uid", "")), {})


# ------------------------------------------------------------------ JSON API

@api.post("/t/{tenant}/reader/inspect", summary="Read the card on this machine's reader and decode it")
def reader_api(ctx: TenantContext = Depends(READ)):
    r = R.inspect(ctx)
    if not r["present"]:
        return r

    def app_json(a):
        out = {"kind": a["kind"], "aid": a["aid"], "site": a["site"].name if a.get("site") else None,
               "problems": a["problems"]}
        if a["kind"] == "user" and "header" in a:
            out.update(credential_id=a["header"]["credential_id"],
                       person=a["person"].name if a.get("person") else None,
                       entries=a["entries"], valid_until=a["header"]["valid_until"],
                       issued_at=a["header"]["issued_at"], opens_now=[d.number for d in a["opens"]])
        if a.get("bundle"):
            b = a["bundle"]
            out["bundle"] = {k: b[k] for k in ("site_aid", "target_device", "sequence", "issued_at",
                                               "valid_until", "records", "length")}
        if a.get("identity"):
            out["identity"] = a["identity"]
        return out
    return {"present": True, "uid": r["uid"], "type": r["type"], "aids": r["aids"],
            "applications": [app_json(a) for a in r["apps"]]}


@api.post("/t/{tenant}/reader/write-user", summary="Write a person's card onto the card on the reader")
def reader_write_user_api(site_id: int, person_id: int, uid: str, replace: bool = False,
                          ctx: TenantContext = Depends(READ)):
    site = ctx.site(site_id)
    r = ST.write_user(ctx, site, ctx.get(Person, person_id, site), uid.upper(), replace)
    return {"ok": r["ok"], "message": r["message"],
            "steps": [{"desc": x["desc"], "ok": x["ok"]} for x in r["results"]]}


# ------------------------------------------------------------------ encoder agent (server mode)

def _agent_op(request: Request):
    """The operator behind the agent's API token — READ-ONLY: while the card station waits for the agent,
    its own request holds the database's write lock, so the agent's requests must never write."""
    import hashlib
    from datetime import datetime, timezone

    from ...core.models import ApiToken
    from ...core.security import _bearer
    tok = _bearer(request)
    if not tok:
        raise HTTPException(401, "the encoder agent authenticates with an API token")
    with request.app.state.db.sessionmaker() as db:
        row = db.scalar(select(ApiToken).where(ApiToken.token_hash == hashlib.sha256(tok.encode()).hexdigest()))
        now = datetime.now(timezone.utc)
        if row is None or not row.operator.active or \
                (row.expires_at and row.expires_at.replace(tzinfo=timezone.utc) < now):
            raise HTTPException(401, "invalid API token")
        return row.operator_id


@api.get("/agent/next", summary="Encoder agent: wait for the next reader job (long poll)")
def agent_next(request: Request, name: str = "", op_id: int = Depends(_agent_op)):
    job = R.broker(request.app).next(op_id, name[:60])
    return {"id": job.id, "cmds": job.cmds} if job else None


class AgentResult(BaseModel):
    outs: list[str] | None = None
    error: str | None = None


@api.post("/agent/result/{job_id}", summary="Encoder agent: output of a reader job")
def agent_result(job_id: int, body: AgentResult, request: Request, op_id: int = Depends(_agent_op)):
    return {"ok": R.broker(request.app).result(op_id, job_id, body.outs, body.error)}


MODULE = Module(
    name="reader", title="Card station", api=api, ui=ui, requires=["sites", "people", "locks", "cards", "sharing"],
    nav=[NavItem("Card station", "/t/{tenant}/reader", "tenant", "site.read", 20)],
)

