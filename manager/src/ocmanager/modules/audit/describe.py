"""Audit events as sentences people can read.

"card.written site 4F4331 job 6" -> "wrote a maintenance card (2 blacklist
entries, 3 profiles) onto card 042EAE32A02290" · St. Example Hospital, with a
link to the card job. Names (person, lock, job summary) are looked up in the
tenant's own data; anything unknown falls back to the raw action + target.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select

from ...core.models import AuditEvent

KIND = {"user": "a user card", "maintenance": "a maintenance card", "blacklist": "a blacklist card",
        "commissioning": "a commissioning card", "decommission": "a decommission card",
        "reassign": "a reassignment card"}
STATUS_VERB = {"blacklisted": "blacklisted", "retired": "retired", "active": "re-activated"}


@dataclass
class Line:
    text: str              # the sentence (plain text)
    site: str | None = None
    href: str | None = None
    tone: str = ""         # "", "ok", "warn", "bad"


class Describer:
    """Describes events of ONE tenant; caches lookups across a list of events."""

    def __init__(self, ctx):
        from ..sites.models import Site
        self.ctx = ctx
        self.t = f"/t/{ctx.tenant.slug}"
        self.sites = {s.aid: s for s in ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant.id))}

    # --------------------------------------------------------------- lookups
    def _site(self, target: str):
        m = re.match(r"site ([0-9A-F]{6})", target or "")
        return self.sites.get(m.group(1)) if m else None

    def _num(self, target: str, word: str):
        m = re.search(rf"{word} (\S+)", target or "")
        return m.group(1) if m else None

    def _job(self, site, target):
        from ..cards.models import CardJob
        jid = self._num(target, "job")
        if not (site and jid and jid.isdigit()):
            return None
        job = self.ctx.db.get(CardJob, int(jid))
        return job if job is not None and job.site_id == site.id else None

    def _cred(self, site, number):
        from ..people.models import Credential
        if not (site and number and str(number).isdigit()):
            return None
        return self.ctx.db.scalar(select(Credential).where(Credential.site_id == site.id,
                                                           Credential.number == int(number)))

    def _lock(self, site, device):
        from ..locks.models import Lock
        if not (site and device):
            return None
        return self.ctx.db.scalar(select(Lock).where(Lock.site_id == site.id, Lock.device_id == device))

    # --------------------------------------------------------------- sentences
    def line(self, e: AuditEvent) -> Line:
        try:
            return self._line(e)
        except Exception:  # noqa: BLE001 — never break a page over a description
            return Line(f"{e.action} {e.target}")

    def _line(self, e: AuditEvent) -> Line:
        a, t, d = e.action, e.target or "", e.detail or {}
        site = self._site(t)
        sname = site.name if site else None
        base = f"{self.t}/s/{site.id}" if site else None

        if a == "card.written":
            job = self._job(site, t)
            kind = KIND.get(d.get("kind") or (job.kind if job else ""), "a card")
            what = f"{kind}" + (f" — {job.summary}" if job and job.summary else "")
            onto = f" onto card {d['uid']}" if d.get("uid") else ""
            return Line(f"wrote {what}{onto}", sname, f"{base}/cards/{job.id}" if job else None, "ok")
        if a in {f"card.{k}" for k in KIND}:
            job = self._job(site, t)
            summary = d.get("summary") or (job.summary if job else "")
            return Line(f"prepared {KIND[a[5:]]}" + (f" — {summary}" if summary else ""), sname,
                        f"{base}/cards/{job.id}" if job else None)
        if a == "card.failed":
            what = KIND.get(d.get("kind", ""), "a card")
            step = d.get("step", "")
            return Line(f"writing {what} FAILED" + (f" at “{step.strip()}”" if step else "")
                        + " — nothing was changed", sname, None, "bad")
        if a == "card.cancel":
            return Line(f"cancelled {KIND.get(d.get('kind', ''), 'a card job')}", sname)
        if a == "card.remove_app":
            card = self._num(t, "card")
            return Line(f"removed application {d.get('aid', '?')} from card {card}", None, None,
                        "" if d.get("ok", True) else "bad")
        if a == "card.erase":
            card = self._num(t, "card")
            apps = ", ".join(d.get("aids") or []) or "no applications"
            return Line(f"erased card {card} (had: {apps})", None, None, "warn")
        if a == "card.inspect":
            return Line(f"read card {self._num(t, 'card')}")
        if a == "card.plan":
            return Line("showed the Proxmark commands for a card job", sname)

        if a == "credential.status":
            number = self._num(t, "credential")
            cred = self._cred(site, number)
            who = f" of {cred.person.name}" if cred else ""
            verb = STATUS_VERB.get(d.get("new"), f"set to {d.get('new')}")
            note = f" — {d['note']}" if d.get("note") else ""
            return Line(f"{verb} card {number}{who}{note}", sname,
                        f"{base}/people/{cred.person_id}" if cred else None,
                        "bad" if d.get("new") == "blacklisted" else "")
        if a == "credential.add":
            number = self._num(t, "credential")
            cred = self._cred(site, number)
            return Line(f"gave {d.get('person', 'someone')} the new card number {number}", sname,
                        f"{base}/people/{cred.person_id}" if cred else None)
        if a in ("person.save", "person.delete"):
            name = re.sub(r"^site \S+ person ", "", t)
            if a == "person.delete":
                return Line(f"deleted {name}", sname, None, "warn")
            roles = ", ".join(d.get("roles") or []) or "no roles"
            until = f", valid until {d['valid_until'][:10]}" if d.get("valid_until") else ""
            return Line(f"saved {name} (roles: {roles}{until})", sname, f"{base}/people" if base else None)

        if a == "lock.state":
            lock = self._lock(site, self._num(t, "lock"))
            name = (lock.label or lock.device_id) if lock else self._num(t, "lock")
            door = f", door {d['door']}" if d.get("door") else ""
            tone = "ok" if d.get("new") == "owned" else ("warn" if d.get("new") in ("commissioning", "decommissioning") else "")
            return Line(f"lock {name}: {d.get('old')} → {d.get('new')}{door}", sname,
                        f"{base}/locks/{lock.id}" if lock else None, tone)
        if a in ("lock.register", "lock.update", "lock.delete"):
            dev = self._num(t, "lock")
            lock = self._lock(site, dev)
            verb = {"lock.register": "registered", "lock.update": "renamed", "lock.delete": "removed"}[a]
            label = f" “{d['label']}”" if d.get("label") else ""
            return Line(f"{verb} lock {dev}{label}", sname, f"{base}/locks/{lock.id}" if lock else None)

        for kind, word in (("zone", "zone"), ("door", "door"), ("profile", "time profile"), ("role", "role")):
            if a == f"{kind}.save":
                n = self._num(t, kind)
                extra = ""
                if kind == "door" and "zones" in d:
                    extra = f", zones {', '.join(map(str, d['zones'])) or '—'}"
                if kind == "profile" and d.get("days"):
                    ivs = ", ".join(f"{i['from']}–{i['to']}" for i in d.get("intervals", []))
                    extra = f": {' '.join(d['days'])} {ivs}"
                if kind == "role" and "entries" in d:
                    extra = f" ({len(d['entries'])} rights)"
                name = f" “{d['name']}”" if d.get("name") else ""
                return Line(f"saved {word} {n}{name}{extra}", sname,
                            f"{base}/{'profiles' if kind == 'profile' else kind + 's'}" if base else None)
            if a == f"{kind}.delete":
                return Line(f"deleted {word} {self._num(t, kind)}", sname, None, "warn")

        simple = {
            "site.create": "created the site", "site.import": "imported the site from site.json",
            "site.update": "changed the site settings", "site.delete": "DELETED the site",
            "site.export": "exported site.json", "login": "logged in", "login.failed": "failed to log in",
            "account.password": "changed their password", "account.password_reset_cli": "password was reset",
            "token.create": "created an API token", "token.delete": "revoked an API token",
            "tenant.create": "created this organisation", "operator.create": "created an account",
            "operator.update": "changed an account", "tenant.active": "enabled/disabled the organisation",
        }
        if a in simple:
            tone = "bad" if a in ("site.delete", "login.failed") else ""
            extra = " with the PUBLIC DEV TEST KEYS" if a == "site.import" and d.get("dev_keys") else ""
            return Line(simple[a] + extra, sname, base if a.startswith("site.") and base else None, tone)
        if a == "member.set":
            who = t.split("/")[-1]
            role = d.get("role")
            return Line(f"made {who} {role}" if role else f"removed {who} from the organisation")
        return Line(f"{a} {t}".strip(), sname)


def describe(ctx, events) -> list[tuple[AuditEvent, Line]]:
    d = Describer(ctx)
    return [(e, d.line(e)) for e in events]
