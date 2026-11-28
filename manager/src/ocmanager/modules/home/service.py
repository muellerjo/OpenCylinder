"""Start page: what is the state of this tenant, and what needs doing?"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from ...core.models import AuditEvent
from ...core.tenancy import TenantContext
from ..sites.models import Site

# changes that only reach the locks with the next maintenance card
MAINT_ACTIONS = ("credential.status", "profile.save", "profile.delete", "site.update")


def _utc(dt):
    return None if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))


def _modules(ctx) -> set[str]:
    return {m.name for m in ctx.request.app.state.modules}


def overview(ctx: TenantContext) -> dict:
    mods = _modules(ctx)
    sites = list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id).order_by(Site.name)))
    cards, attention = [], []
    for site in sites:
        c = {"site": site, "doors": len(site.doors), "zones": len(site.zones)}
        base = f"/t/{ctx.tenant.slug}/s/{site.id}"
        if site.dev_keys:
            attention.append({"tone": "warn", "text": f"{site.name} uses the public dev test keys (bench only)",
                              "href": base, "action": "Site"})
        if not site.doors:
            attention.append({"tone": "info", "text": f"{site.name} has no doors yet",
                              "href": base + "/doors", "action": "Add doors"})

        if "people" in mods:
            from ..people import service as P
            people = P.list_people(ctx, site)
            c["people"] = len(people)
            c["blacklist"] = len(P.blacklist(ctx, site))
            if "reader" in mods:
                from ..reader.station import writable_people
                rows = writable_people(ctx, site, limit=100000)
                c["written"] = sum(1 for r in rows if r["prio"] == 5)
                need = [r for r in rows if r["prio"] < 5]
                c["need_card"] = len(need)
                if need and ctx.can("cards.issue"):
                    kinds = {}
                    for r in need:
                        kinds[r["status"]] = kinds.get(r["status"], 0) + 1
                    attention.append({"tone": "warn", "text": f"{site.name}: {len(need)} "
                                      f"{'person needs' if len(need) == 1 else 'people need'} a card — "
                                      + ", ".join(f"{n} {k}" for k, n in kinds.items()),
                                      "href": f"/t/{ctx.tenant.slug}/reader?site={site.id}",
                                      "action": "Card station"})

        if "locks" in mods:
            from ..locks.service import list_locks
            locks = list_locks(ctx, site)
            states: dict[str, int] = {}
            for lk in locks:
                states[lk.state] = states.get(lk.state, 0) + 1
                if lk.state in ("commissioning", "decommissioning"):
                    attention.append({"tone": "warn", "text": f"Lock {lk.label or lk.device_id} ({site.name}): "
                                      f"{lk.state} card written — tap it on the lock, then confirm",
                                      "href": f"{base}/locks/{lk.id}", "action": "Confirm"})
            c["locks"], c["lock_states"] = len(locks), states
            owned = states.get("owned", 0)
            if "cards" in mods and owned and ctx.can("bundles.issue"):
                from ..cards.models import CardJob
                last = ctx.db.scalar(select(CardJob).where(
                    CardJob.site_id == site.id, CardJob.kind.in_(("maintenance", "blacklist")),
                    CardJob.status == "written").order_by(CardJob.id.desc()).limit(1))
                change = ctx.db.scalar(select(func.max(AuditEvent.at)).where(
                    AuditEvent.tenant_id == ctx.tenant.id, AuditEvent.action.in_(MAINT_ACTIONS),
                    AuditEvent.target.like(f"site {site.aid}%")))
                c["last_maintenance"] = _utc(last.updated_at) if last else None
                if change and (last is None or _utc(change) > _utc(last.updated_at)):
                    attention.append({"tone": "warn", "text": f"{site.name}: the locks don't know the latest "
                                      "blacklist / time-profile changes yet — write a maintenance card and tap it "
                                      "on each lock", "href": f"/t/{ctx.tenant.slug}/reader?site={site.id}&kind=maintenance",
                                      "action": "Maintenance card"})
        cards.append(c)

    if not sites and ctx.can("site.write"):
        attention.append({"tone": "info", "text": "No site yet — create one or import a site.json to start",
                          "href": f"/t/{ctx.tenant.slug}/sites", "action": "Create a site"})
    recent = []
    if ctx.can("audit.read"):
        # changes only — card reads stay in the audit log, but would flood this list; a "prepared"
        # card that was then written shows once (as "wrote …")
        from ..audit.describe import describe
        evs = list(ctx.db.scalars(select(AuditEvent).where(
            AuditEvent.tenant_id == ctx.tenant.id, AuditEvent.action.not_in(("card.inspect", "card.plan")))
            .order_by(AuditEvent.id.desc()).limit(40)))
        written = {e.target for e in evs if e.action == "card.written"}
        prepared = {"card.user", "card.maintenance", "card.blacklist", "card.commissioning",
                    "card.decommission", "card.reassign"}
        evs = [e for e in evs if not (e.action in prepared and e.target in written)][:8]
        recent = describe(ctx, evs)
    return {"sites": cards, "attention": attention, "recent": recent, "modules": mods,
            "now": datetime.now(timezone.utc), "tz": sites[0].timezone if sites else None}
