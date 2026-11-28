"""Shared cards — the card belongs to its holder.

No organisation in the middle: every organisation adds its own application to any
card by itself (free create), and removes only its own application with that
application's key. The holder may protect the card with a PIN (protocol/holder.py):
then nobody can erase or take over the card without it — at any manager.

All an organisation configures here is the preselection in the card station.
"""

from __future__ import annotations

import secrets

from sqlalchemy import select

from ...core.tenancy import TenantContext
from ...protocol.holder import INFO_AID
from ..sites.models import Site
from .models import CardPolicy

RESERVED_AIDS = {"4F434B", "4F4349", INFO_AID, "000000"}


def suggest_pin(ctx: TenantContext) -> bool:
    """Preselect "protect this card with a PIN" for new cards? Default: yes (recommended).
    The holder decides per card; this is only the preselection."""
    p = ctx.db.get(CardPolicy, ctx.tenant.id)
    return True if p is None else p.lock_cards


def set_suggest_pin(ctx: TenantContext, value: bool):
    ctx.require("members.manage")
    p = ctx.db.get(CardPolicy, ctx.tenant.id)
    if p is None:
        p = CardPolicy(tenant_id=ctx.tenant.id)
        ctx.db.add(p)
    p.lock_cards = value
    ctx.db.flush()
    ctx.audit("sharing.policy", ctx.tenant.slug, suggest_pin=value)


def random_aid(ctx: TenantContext, avoid: set[str] | None = None) -> str:
    """A random application number: not starting with F or 0, not taken here — so
    independent organisations practically never collide on a shared card."""
    taken = {s.aid for s in ctx.db.scalars(select(Site))} | {s.admin_aid for s in ctx.db.scalars(select(Site))}
    taken |= RESERVED_AIDS | (avoid or set())
    while True:
        aid = secrets.token_hex(3).upper()
        if aid[0] not in "F0" and aid not in taken:
            return aid
