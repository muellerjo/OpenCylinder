"""Shared cards — the card belongs to its holder: what it means, and the PIN preselection."""

from fastapi import APIRouter, Depends, Form
from sqlalchemy import select

from ...core.modules import Module, NavItem
from ...core.tenancy import TenantContext, requires
from ...core.web import attempt, page, redirect
from ..sites.models import Site
from . import models  # noqa: F401
from . import service as SH

ui = APIRouter()
BASE = "/t/{tenant}/sharing"


@ui.get(BASE)
def sharing_page(ctx: TenantContext = Depends(requires("site.read"))):
    sites = list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id).order_by(Site.name)))
    return page(ctx.request, "sharing/page.html", ctx=ctx, sites=sites, suggest_pin=SH.suggest_pin(ctx))


@ui.post(BASE + "/policy")
def policy(pin: str = Form("1"), ctx: TenantContext = Depends(requires("members.manage"))):
    attempt(ctx, ctx.request, lambda: SH.set_suggest_pin(ctx, pin == "1"),
            "New cards: a PIN is suggested (the holder decides)." if pin == "1" else
            "New cards: “leave open” is preselected (the holder can still choose a PIN).")
    return redirect(f"/t/{ctx.tenant.slug}/sharing#policy", ctx.request)


MODULE = Module(
    name="sharing", title="Shared cards", ui=ui, requires=["sites"],
    nav=[NavItem("Shared cards", "/t/{tenant}/sharing", "tenant", "site.read", 25)],
)
