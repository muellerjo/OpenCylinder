"""Platform administration (tenants, operator accounts) and tenant members (owners)."""

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.audit import record
from ...core.models import ROLES, Membership, Operator, Tenant
from ...core.modules import Module, NavItem
from ...core.security import get_db, hash_password, require_platform_admin
from ...core.tenancy import TenantContext, requires
from ...core.web import attempt, flash, page, redirect
from . import service as S

ui = APIRouter()
api = APIRouter(tags=["platform"])


class _Ctx:
    """Minimal ctx for core.web.attempt outside a tenant."""
    def __init__(self, db):
        self.db = db


# ------------------------------------------------------------- tenants

@ui.get("/platform/tenants")
def tenants(request: Request, db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    rows = db.scalars(select(Tenant).order_by(Tenant.slug)).all()
    return page(request, "platform/tenants.html", rows=rows,
                operators=db.scalars(select(Operator).order_by(Operator.username)).all(), roles=ROLES)


@ui.post("/platform/tenants")
def tenant_create(request: Request, slug: str = Form(...), name: str = Form(""), owner: str = Form(""),
                  db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    def go():
        t = S.create_tenant(db, slug, name, op, request)
        owner_op = db.scalar(select(Operator).where(Operator.username == (owner or op.username)))
        if owner_op is None:
            raise HTTPException(400, f"unknown user {owner}")
        S.set_membership(db, t, owner_op, "owner", op, request)
        return t
    attempt(_Ctx(db), request, go, "Tenant created.")
    return redirect("/platform/tenants", request)


@ui.post("/platform/tenants/{tenant_id}/active")
def tenant_active(request: Request, tenant_id: int, active: str = Form(""), db: Session = Depends(get_db),
                  op=Depends(require_platform_admin)):
    t = db.get(Tenant, tenant_id)
    if t:
        t.active = bool(active)
        record(db, "tenant.active", t.slug, {"active": t.active}, operator=op, request=request)
        flash(request, f"Tenant {t.slug} {'enabled' if t.active else 'disabled'}.")
    return redirect("/platform/tenants", request)


@ui.post("/platform/tenants/{tenant_id}/members")
def platform_member(request: Request, tenant_id: int, username: str = Form(...), role: str = Form(...),
                    db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    t = db.get(Tenant, tenant_id)
    target = db.scalar(select(Operator).where(Operator.username == username.strip().lower()))
    if t is None or target is None:
        flash(request, "unknown tenant or user", "error")
    else:
        attempt(_Ctx(db), request, lambda: S.set_membership(db, t, target, role or None, op, request), "Saved.")
    return redirect("/platform/tenants", request)


# ------------------------------------------------------------- operators

@ui.get("/platform/operators")
def operators(request: Request, db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    return page(request, "platform/operators.html",
                rows=db.scalars(select(Operator).order_by(Operator.username)).all())


@ui.post("/platform/operators")
def operator_create(request: Request, username: str = Form(...), password: str = Form(...),
                    display_name: str = Form(""), platform_admin: str = Form(""),
                    db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    attempt(_Ctx(db), request, lambda: S.create_operator(db, username, password, display_name,
                                                         bool(platform_admin), op, request), "Account created.")
    return redirect("/platform/operators", request)


@ui.post("/platform/operators/{op_id}")
def operator_update(request: Request, op_id: int, active: str = Form(""), password: str = Form(""),
                    db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    target = db.get(Operator, op_id)
    if target is None:
        raise HTTPException(404)
    if target.id == op.id and not active:
        flash(request, "You cannot disable your own account.", "error")
        return redirect("/platform/operators", request)
    target.active = bool(active)
    if password:
        try:
            target.password_hash = hash_password(password)
        except ValueError as e:
            flash(request, str(e), "error")
            return redirect("/platform/operators", request)
    target.session_version += 1
    record(db, "operator.update", target.username, {"active": target.active, "password_reset": bool(password)},
           operator=op, request=request)
    flash(request, "Saved; the user's sessions were logged out.")
    return redirect("/platform/operators", request)


# ------------------------------------------------------------- tenant members (owners)

@ui.get("/t/{tenant}/members")
def members(ctx: TenantContext = Depends(requires("members.manage"))):
    rows = ctx.db.scalars(select(Membership).where(Membership.tenant_id == ctx.tenant.id)).all()
    return page(ctx.request, "platform/members.html", ctx=ctx, rows=rows, roles=ROLES)


@ui.post("/t/{tenant}/members")
def member_set(username: str = Form(...), role: str = Form(""),
               ctx: TenantContext = Depends(requires("members.manage"))):
    target = ctx.db.scalar(select(Operator).where(Operator.username == username.strip().lower()))
    if target is None:
        flash(ctx.request, "unknown user — a platform admin creates accounts", "error")
    else:
        attempt(ctx, ctx.request, lambda: S.set_membership(ctx.db, ctx.tenant, target, role or None,
                                                           ctx.operator, ctx.request), "Saved.")
    return redirect(f"/t/{ctx.tenant.slug}/members", ctx.request)


# ------------------------------------------------------------- JSON API

class TenantIn(BaseModel):
    slug: str
    name: str = ""
    owner: str | None = None


class MemberIn(BaseModel):
    username: str
    role: str | None


@api.get("/platform/tenants")
def api_tenants(db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    return [{"id": t.id, "slug": t.slug, "name": t.name, "active": t.active}
            for t in db.scalars(select(Tenant).order_by(Tenant.slug))]


@api.post("/platform/tenants", status_code=201)
def api_tenant_create(data: TenantIn, request: Request, db: Session = Depends(get_db),
                      op=Depends(require_platform_admin)):
    t = S.create_tenant(db, data.slug, data.name, op, request)
    owner = db.scalar(select(Operator).where(Operator.username == (data.owner or op.username)))
    if owner is None:
        raise HTTPException(400, "unknown owner")
    S.set_membership(db, t, owner, "owner", op, request)
    return {"id": t.id, "slug": t.slug, "name": t.name}


@api.get("/t/{tenant}/members")
def api_members(ctx: TenantContext = Depends(requires("members.manage"))):
    return [{"username": m.operator.username, "role": m.role}
            for m in ctx.db.scalars(select(Membership).where(Membership.tenant_id == ctx.tenant.id))]


@api.put("/t/{tenant}/members")
def api_member_set(data: MemberIn, ctx: TenantContext = Depends(requires("members.manage"))):
    target = ctx.db.scalar(select(Operator).where(Operator.username == data.username.lower()))
    if target is None:
        raise HTTPException(404, "unknown user")
    S.set_membership(ctx.db, ctx.tenant, target, data.role, ctx.operator, ctx.request)
    return {"username": target.username, "role": data.role}


# ------------------------------------------------------------- backup

@ui.get("/platform/backup")
def backup_page(request: Request, db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    from ...core import backup as BK
    from ...core import migrate
    st = request.app.state.settings
    key, from_file = BK.kek(st)
    sqlite = st.db_url.startswith("sqlite:///")
    return page(request, "platform/backup.html", fingerprint=BK.fingerprint(key), key_from_file=from_file,
                sqlite=sqlite, data_dir=st.data_dir.resolve(), revision=migrate.current(request.app.state.db.engine))


@ui.get("/platform/backup/database.zip")
def backup_download(request: Request, db: Session = Depends(get_db), op=Depends(require_platform_admin)):
    import tempfile
    from pathlib import Path

    from fastapi.responses import Response

    from ...core import backup as BK
    try:
        with tempfile.TemporaryDirectory() as tmp:
            z = BK.make_backup(request.app.state.settings, Path(tmp))
            data, name = z.read_bytes(), z.name
    except BK.BackupError as e:
        raise HTTPException(400, str(e)) from None
    record(db, "platform.backup", name, {"bytes": len(data)}, operator=op, request=request)
    db.commit()
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@ui.post("/platform/backup/key")
def backup_key(request: Request, password: str = Form(""), db: Session = Depends(get_db),
               op=Depends(require_platform_admin)):
    from fastapi.responses import Response

    from ...core import backup as BK
    from ...core.security import verify_password
    if not verify_password(op, password):
        record(db, "platform.backup_key", "refused", {"reason": "wrong password"}, operator=op, request=request)
        db.commit()
        flash(request, "Wrong password — the key file was not downloaded.", "error")
        return redirect("/platform/backup", request)
    name, text = BK.key_file_text(request.app.state.settings)
    record(db, "platform.backup_key", name, operator=op, request=request)
    db.commit()
    return Response(text, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


MODULE = Module(
    name="platform", title="Platform & members", api=api, ui=ui,
    nav=[NavItem("Tenants", "/platform/tenants", "platform", None, 10),
         NavItem("Accounts", "/platform/operators", "platform", None, 20),
         NavItem("Backup", "/platform/backup", "platform", None, 30),
         NavItem("Members", "/t/{tenant}/members", "tenant", "members.manage", 80)],
)
