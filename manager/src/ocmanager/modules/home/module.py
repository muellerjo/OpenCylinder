"""Start page of a tenant (/t/{tenant}) — the logo leads here."""

from fastapi import APIRouter, Depends

from ...core.modules import Module, NavItem
from ...core.tenancy import TenantContext, requires
from ...core.web import page
from . import service as H

ui = APIRouter()


@ui.get("/t/{tenant}")
def start(ctx: TenantContext = Depends(requires("site.read"))):
    return page(ctx.request, "home/start.html", ctx=ctx, o=H.overview(ctx))


MODULE = Module(
    name="home", title="Start page", ui=ui, requires=["sites"],
    nav=[NavItem("Start", "/t/{tenant}", "tenant", "site.read", 5)],
)
