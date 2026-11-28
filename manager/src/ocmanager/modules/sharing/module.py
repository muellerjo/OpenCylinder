"""Shared cards — several independent organisations on one card (DESFire DAM)."""

import json

from fastapi import APIRouter, Depends, Form
from fastapi.responses import JSONResponse

from ...core.modules import Module, NavItem
from ...core.tenancy import TenantContext, requires
from ...core.web import attempt, flash, page, redirect
from ...protocol.dam import APP_BLOCKS, DEFAULT_QUOTA
from ..sites.models import Site
from . import models  # noqa: F401
from . import service as SH
from .models import DamGrant

ui = APIRouter()
BASE = "/t/{tenant}/sharing"


@ui.get(BASE)
def sharing_page(show: int | None = None, ctx: TenantContext = Depends(requires("site.read"))):
    from sqlalchemy import select
    sites = list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id).order_by(Site.name)))
    o = SH.owner(ctx)
    shown = None
    if show and o and ctx.can("members.manage"):
        g = ctx.db.get(DamGrant, show)
        if g is not None and g.tenant_id == ctx.tenant.id:
            shown = (g, json.dumps(SH.grant_doc(ctx, g), indent=2))
    return page(ctx.request, "sharing/page.html", ctx=ctx, owner=o, grants=SH.grants(ctx) if o else [],
                sites=sites, modes={s.id: SH.site_cards(ctx, s) for s in sites}, shown=shown,
                suggest=SH.random_aid(ctx), quota=DEFAULT_QUOTA, min_quota=APP_BLOCKS)


@ui.post(BASE + "/owner")
def become_owner(dev_keys: str = Form(""), ctx: TenantContext = Depends(requires("members.manage"))):
    attempt(ctx, ctx.request, lambda: SH.become_owner(ctx, bool(dev_keys)),
            "Your organisation now hands out cards: the DAM keys are generated and sealed." if not dev_keys else
            "Card owner set up with the PUBLIC DEV TEST DAM keys (bench only).")
    return redirect(f"/t/{ctx.tenant.slug}/sharing", ctx.request)


@ui.post(BASE + "/grants")
def grant(label: str = Form(...), aid: str = Form(...), quota: int = Form(DEFAULT_QUOTA),
          ctx: TenantContext = Depends(requires("members.manage"))):
    g, ok = attempt(ctx, ctx.request, lambda: SH.issue_grant(ctx, label, aid, quota),
                    "Slot granted. Send the grant file to the other organisation.")
    return redirect(f"/t/{ctx.tenant.slug}/sharing" + (f"?show={g.id}#grant" if ok else ""), ctx.request)


@ui.get(BASE + "/grants/{grant_id}.json")
def grant_file(grant_id: int, ctx: TenantContext = Depends(requires("members.manage"))):
    g = ctx.db.get(DamGrant, grant_id)
    if g is None or g.tenant_id != ctx.tenant.id:
        return JSONResponse({"detail": "not found"}, status_code=404)
    ctx.audit("sharing.export", f"slot {g.slot} aid {g.aid}", label=g.label)
    return JSONResponse(SH.grant_doc(ctx, g), headers={
        "Content-Disposition": f'attachment; filename="opencylinder-grant-{g.aid}-slot{g.slot}.json"'})


@ui.post("/t/{tenant}/s/{site_id}/card-mode")
def card_mode(site_id: int, mode: str = Form(...), grant: str = Form(""),
              ctx: TenantContext = Depends(requires("site.write"))):
    site = ctx.site(site_id)
    msg = {"open": "This site now writes open cards.",
           "dam_owner": "This site now writes into its own slot on your shared cards.",
           "dam_guest": "Grant imported — this site now writes into the slot it was granted."}.get(mode, "Saved.")
    attempt(ctx, ctx.request, lambda: SH.set_mode(ctx, site, mode, grant), msg)
    return redirect(f"/t/{ctx.tenant.slug}/s/{site.id}#cards", ctx.request)


MODULE = Module(
    name="sharing", title="Shared cards (DAM)", ui=ui, requires=["sites"],
    nav=[NavItem("Shared cards", "/t/{tenant}/sharing", "tenant", "site.read", 25)],
)
