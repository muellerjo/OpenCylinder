# OpenCylinder Manager

Your own access-control office in the browser: doors, zones, time profiles,
people, their cards, your locks and the signed admin cards. It runs on your
own computer, needs no cloud, no account and no internet, and is one command
to start.

![Card station with a real card](docs/screenshots/12-station.png)

**Highlights:**

- **Shared cards: one card, many organisations, no vendor, no issuer.** Each
  organisation runs its own manager with its own keys and adds its site to any
  card by itself. Nothing is exchanged, nobody has to be asked. The card
  belongs to its **holder**: an optional PIN protects it against being erased,
  and the holder can switch on random UID for privacy ([details](#shared-cards)).
- **Card station:**
  - **Reading:** a card on the reader is detected by itself and explained
    completely: chip data, the genuine-NXP check, free memory, files and raw
    bytes, the holder, rights, expiry, "up to date?", and the doors it opens
    right now.
  - **Writing:** a person's card is written in about 4 seconds, verified by
    reading it back, and other sites' applications are never erased. Reused,
    lost and wrong cards are handled as explicit choices.
- **Start page:** shows what needs doing next. People without a card, locks
  waiting for confirmation, and locks behind on the blacklist all come with a
  one-click fix.
- **Your locks, your keys:** commissioning cards are encrypted to exactly one
  lock, and maintenance cards are signed by your site. No vendor anywhere.
- **Access matrix:** who opens which door, at any time, with the lock's own
  logic.
- **Built to be trusted:**
  - **Data:** several organisations stay strictly separated, and every action
    is audited.
  - **Keys:** site keys are sealed and never shown.
  - **Checks:** the CSRF check and the strict content policy are on, and the
    bytes are identical to the reference scripts.
  - **Tests:** 61 automated tests and a bench-verified card chain.

## Start

```bash
python3 manager/app.py            # then open http://127.0.0.1:8243
```

That's all you need.

- **First start:** the browser asks for a user name and password. Leave "load the example hospital" ticked to get a complete example site to play with.
- **Forgot your password?** `python3 manager/app.py --reset-password USER` (without USER it lists the users).
- **Start over:** stop it (Ctrl+C) and delete `manager/data/`.
- **Other port, or reachable from your network:** add `--port 8250` and/or `--host 0.0.0.0`.
- **Missing packages?** The script tells you the one line to run. It uses `manager/.venv` automatically.

<p><img src="docs/screenshots/01-setup.png" width="420" alt="First start"></p>

## What you do with it

The **start page** (click the OpenCylinder logo) shows what needs doing next.

1. **Describe the building.** Add doors and zones (a zone groups doors, e.g. "Ward 1"), plus time profiles such as "Day shift 06–20".
2. **Add people.** Give each person roles (templates like "Nurse, ward 1") and individual extras. The **access matrix** shows at once who opens which door at any time, using the lock's own decision logic.
3. **Write cards in the card station.** Put a card on the Proxmark3; the station detects it and shows what it holds, one line per fact. On the right, everyone who can get a card is listed, with who needs one first; type to filter. Pick a person, check what will happen, and click **Write**. The card is written, read back and shown as "written and verified" in about 4 seconds. Maintenance and lock cards work the same way. The Proxmark3 client in `~/proxmark3` is found automatically.
4. **Commission locks.** Find out which lock is which with an **identify card**: prepare it in the card station, tap it on the lock (blank or commissioned), put it back on the reader, and click **Register this lock** — no engraving or serial cable needed. (The QR text from the engraving works too.) On the lock's page, click **Commissioning card**: the station opens with the lock and door already selected. Tap the card on the lock, then click "confirm".
5. **Keep locks up to date.** A lost card goes on the blacklist. Profile or time-zone changes travel with a signed **maintenance card** that you tap on the locks.

**How the card station keeps writing safe and fast:**

- **No needless erasing.** A person's card is added next to other applications, or updated in place when it already exists. Only "Erase card" formats.
- **Right card only.** A write is refused if a different card is on the reader than the one you planned it for.
- **Real cases are explicit choices:**
  - the card belongs to someone else: their credential is retired;
  - the person already has another card: replacing it blacklists the old one;
  - an admin card would go onto a user card: you get a warning, and "Card tools" removes it again.
- **Nothing half-done.** If a write fails, nothing changes in the manager.
- **You always see what's happening.** A read or write shows a box with what it is doing and a running timer, and the station is locked until it's done.
- **Every card explained.** For each card the station shows its owner, its rights, which doors it opens now, and whether it is out of date (one click: "Update this card"), blacklisted, stale or wrongly signed.
- **No reader?** The person, lock and card-history pages can still prepare Proxmark3 commands to copy.

## Tour

![Start page](docs/screenshots/00-start.png)
**Start page.** Click the OpenCylinder logo to get here.
- **Quick actions** across the top.
- **Needs attention:** people who need a card, locks waiting for confirmation, locks that don't know the latest blacklist or profiles yet, sites with dev keys. Each item has a button that goes straight to the right place.
- **One card per site:** people, cards written, cards still needed, blacklist, locks, and the last maintenance card.
- **Latest activity.**

| | |
|---|---|
| ![Sites](docs/screenshots/02-sites.png) **Sites.** One per DESFire application, each with its own keys. Create one, or import a `site.json`. | ![Doors](docs/screenshots/08-doors.png) **Doors and zones.** Includes which lock sits where. |
| ![Person](docs/screenshots/05-person.png) **A person.** Their cards, what the card will carry, roles and extra rights. | ![Card job](docs/screenshots/06-card-job.png) **Card job.** Proxmark3 commands for this card's UID (per-card keys only). |
| ![Card station](docs/screenshots/12-station.png) **Card station.** A real card on the bench. Left: the chip (type, version, free memory, production date, genuine-NXP check) with clickable application chips — yours in blue, other sites' in grey, a red "!" where something is wrong — then each application, one line per fact. Here the station catches a real mistake: a user card that also carries an admin application opens no door, and one click removes it; "Files and raw data" and "Raw reader output" show the files, access rights and raw bytes. Right: everyone who can get a card, with who needs one first; search filters the list. | ![Access matrix](docs/screenshots/03-access-matrix.png) **Access matrix.** Who opens which door at any time. |
| ![Lock](docs/screenshots/07-lock.png) **A lock.** Identity, state, and cards for commissioning, reassignment and decommissioning. | ![Cards](docs/screenshots/09-cards.png) **Cards and bundles.** Every prepared card, with signed sequence numbers. |

Dark mode follows your system setting:

<p><img src="docs/screenshots/10-dark.png" width="640" alt="Dark mode"></p>

## Good to know

- **Offline.** One Python process with SQLite. It never contacts the internet: no CDN, no cloud, no telemetry.
- **Several organisations.** One installation can serve several tenants, each strictly isolated. Each member has a role: owner, admin, operator or auditor.
- **Your keys stay sealed.** Site keys are encrypted at rest and never shown. A copy of the database alone reveals nothing.
- **One implementation of the wire formats.** The GUI and the example scripts in `examples/hospital/` use the same `protocol/` package. Known-answer tests pin the bytes to values recorded from the original, independent scripts.
- **Status: v0.1, tested on the bench (2026-11-28).** Every card in the full chain was written by the manager onto a real DESFire EV3 and tapped on the bench lock (the card station was then re-tested on the same card):
  1. decommission → FACTORY;
  2. commissioning → OWNED, door 4;
  3. user card → OPEN;
  4. maintenance card → blacklist applied;
  5. the same user card → DENY blacklisted.

  Not for a real door yet.

## Shared cards

![Shared cards](docs/screenshots/14-sharing.png)

**The idea:** a hospital, an EMS station and a household each run their own
OpenCylinder. Their people carry **one** DESFire EV2/EV3 card holding all
three applications. Every organisation uses its own keys, and none can read,
change or forge another's application.

**No organisation in the middle.** The card's key settings allow *free
create*: every organisation creates its own application, with its own keys,
on any card, and removes only its own application (with that application's
key). No grants, no card issuer, nothing exchanged.

**The holder decides: PIN or open** (in the card station, for each card; the
organisation only sets the preselection under Shared cards → "New cards — what
to suggest"):

| | What happens | Consequences |
|---|---|---|
| **🔒 Protect with a PIN** (preselected, recommended) | After writing, the card master key becomes Argon2id(PIN, salt); the salt sits in a free-read info application (4F434F) on the card | nobody can erase the card, change the PIN or switch on random UID without the PIN; with it the card can be reset at **any** OpenCylinder manager; a forgotten PIN only means the card can never be erased (it keeps working) |
| **Leave the card open** | factory card master key | nothing to remember; your data stays secret all the same; but **anyone with a reader can erase the card** |

![Writing a card: the holder chooses PIN or open](docs/screenshots/15-station-pin.png)

**Backup code** (optional, ticked by default): when a card is protected, the
station also shows a random 20-character code (`XXXXX-XXXXX-XXXXX-XXXXX`) **once**,
to print or write down. It works everywhere instead of the PIN, so a forgotten
PIN is no longer the end. The card stores the card key wrapped with the code
(the code has 100 bits, so the public blob is safe; the PIN itself is never
stored anywhere). Changing the PIN issues a new code.

**Card tools** (card station) for the holder, with the PIN: change the PIN,
remove it (the card becomes open, its applications stay), reset the card (empty
factory card), switch on **random UID**. For any card: remove your own
applications. Open cards only: erase. (Removing your own application from a shared card needs the
patched Proxmark3 client: [`tools/proxmark3/`](../tools/proxmark3/README.md).)

The chip panel shows the protection: **🔒 holder's PIN**, **open**, or
**🔒 closed** (another system holds the card master key and forbids free create:
nothing can be added).

**Random UID** (optional, irreversible, needs the PIN or the backup code): the card answers every
reader with a new random 4-byte ID. Your sites still find the real UID through
key 2 of their own application (`GetCardUID`), and so does the lock firmware. An
organisation that isn't on the card yet needs the holder's PIN once to add its
site. Admin and lock cards need a card with a fixed UID. Why only with a PIN:
on an open card anyone could still read the real UID with the public factory
key, so random UID would hide nothing. **Verified on the real EV3 (2026-11-29):**
the card answers with `08 …` random IDs, and the manager finds the real UID
through key 2 of the hospital application and decodes the card completely. The bench lock opened for it too
(real UID via key 2 + `GetCardUID`, OPEN in about 100 ms).

**Why not DAM?** DESFire's *Delegated Application Management* would make one
organisation the card issuer that grants everybody else a slot. That issuer
would be a party everybody depends on: no grant, no site; no issuer, no new
sites ever; only the issuer can reset a card. All DAM adds is memory quotas
against junk applications, a nuisance the holder can fix with the PIN. So the
manager doesn't use DAM, and the Shared cards page explains why. The protocol
code (`src/ocmanager/protocol/dam.py`) stays, verified on a real EV3, for
anyone who needs it.

**On the bench (2026-11-28), real DESFire EV3:**
1. A user card was written with a PIN.
2. A stranger could add his own application, but could neither delete the
   hospital's application nor erase the card.
3. The manager refused to remove the stranger's application.
4. A wrong PIN was refused for a reset; the right PIN reset the card to an
   empty factory card.

Tests run two **separate installations** against the same (simulated) card,
with and without random UID.

## Scripted setup (`ocm` CLI)

```bash
cd manager
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
export OCM_DATA_DIR=./data                       # database + key files (git-ignored)

.venv/bin/ocm init --admin alice                 # first platform admin (asks for a password)
.venv/bin/ocm create-tenant hospital "St. Example Hospital" --owner alice
# bench: import the example site with its PUBLIC dev test keys, so existing dev
# cards and the bench lock keep working
.venv/bin/ocm import-site hospital ../examples/hospital/site.json \
    --dev-pem ../examples/hospital/dev_management_key.pem
.venv/bin/ocm serve                              # http://127.0.0.1:8243
```

If you import without `--dev-pem`, the manager generates fresh random keys. Do that for a real site.

To let the manager write cards itself, attach a Proxmark3 and set `OCM_PM3_PATH=~/proxmark3/pm3` (optional: `OCM_PM3_PORT=/dev/ttyACM1`). Card jobs then get a "write" button. Without it, the manager shows the Proxmark commands to copy.

## Backup and restore

Platform admins: **Backup** in the sidebar. A backup is **two files, kept in two
different places**:

| | What | Where to keep it |
|---|---|---|
| `ocm-backup-<time>.zip` | the database (a consistent snapshot of the running manager) | NAS, backup drive — make one regularly |
| `ocm-key-<fingerprint>.key` | the key that unlocks the site keys in the database | once, separately: USB stick in a safe, password manager, paper. Download needs your password. |

Either file alone is useless — to a thief, and to you. From the command line:

```bash
manager/.venv/bin/ocm backup --out /backups --key-out /media/usb-stick
# restore (manager stopped): checks first that backup and key fit and that the
# key really opens the site keys; the current data is moved aside, not deleted
manager/.venv/bin/ocm restore ocm-backup-….zip --key ocm-key-….key --check
manager/.venv/bin/ocm restore ocm-backup-….zip --key ocm-key-….key
```

PostgreSQL installations use `pg_dump` for the database and keep the key the same way.

![Backup page](docs/screenshots/16-backup.png)

## Database migrations

Updating is `git pull` and starting the manager again: changed requirements are
installed once into `manager/.venv` by `app.py`, and the database is brought to
the current schema (Alembic) on start. An installation from before migrations
is stamped once with the baseline; nothing is changed.

- A **new table** (also in a feature module) needs nothing — it is created.
- A **change to an existing table** needs a revision in
  `src/ocmanager/migrations/versions/`. `ocm db revision "what changes"`
  autogenerates one against your database (it never drops tables it doesn't
  know). Review it, test it on a copy, commit it.
- `ocm db status` shows the revision.

## Architecture

```
src/ocmanager/
  protocol/        pure wire formats, no web: card, bundle, an10922, commissioning, decision, encoder
                   (also used by examples/hospital/*.py; card + decision need only the standard library)
  core/            config, db (SQLAlchemy 2), vault, security (auth, CSRF, tokens), tenancy, audit,
                   module registry, web helpers
  modules/         one package per feature:
    auth           login, account, personal API tokens
    platform       tenants, operator accounts, tenant members
    sites          sites, sealed keys, zones, doors, time profiles, site.json import/export
    people         roles, cardholders, credentials, blacklist
    locks          lock registry (QR identity), states
    cards          card jobs: user, maintenance, blacklist, commissioning, reassign, decommission
                   + Proxmark3 plans and the local runner
    access         access matrix (the lock's decision logic on real card bytes)
    audit          append-only audit log
  web/             Jinja2 templates + static (own CSS, vendored htmx 2.0.4, tiny app.js)
```

**Every module has the same layers:**
- `models.py`
- `schemas.py` (Pydantic)
- `service.py` (business logic)
- `api.py` (JSON under `/api/v1`)
- `ui.py` (HTML)
- `module.py` (registration)

**How modules connect:**
- The JSON API and the HTML UI call the same service functions.
- Modules talk to each other only through service functions and hooks (`sites.IMPORT_HOOKS`, `EXPORT_HOOKS`, `USAGE_HOOKS`).
- `OCM_MODULES` picks which modules to load.
- Third-party packages add modules through the entry-point group `ocmanager.modules` (see `core/modules.py`).

**UI:** server-rendered HTML with htmx (`hx-boost`, live search, live matrix). There is no Node build. Every page also works without JavaScript.

**API:** the OpenAPI schema is at `/api/openapi.json`. Swagger UI is switched off because it loads from a CDN. Authenticate with a session cookie plus `X-CSRF-Token`, or with `Authorization: Bearer ocm_…` (create the token under *Account*).

## Multi-tenancy and roles

| Concept | What it is |
|---|---|
| Tenant | An organisation. It owns sites, and each site has its own keys, people and locks. |
| Operator | A login account. It is a member of tenants, with one role per tenant. |
| Platform admin | Creates tenants and accounts. Sees a tenant's data **only as a member** of it. |

| Role | May |
|---|---|
| owner | Everything, including members and deleting sites |
| admin | Structure, locks, signed bundles, all cards, audit |
| operator | People, credentials and user cards |
| auditor | Read everything, plus the audit log |

**How isolation works:**
- Every tenant route goes through `core/tenancy.py:tenant_ctx`, which checks the caller's membership.
- Rows are loaded only through `ctx.site()` / `ctx.get()`, which prove the row belongs to the tenant and the site.
- A foreign tenant gets 404, not 403, so it cannot even learn that a tenant exists.
- `tests/test_web.py::test_tenant_isolation_and_roles` checks this.

## Security

**Site keys** (5 AES masters plus the ECDSA management key):
- They are sealed with AES-256-GCM under a key-encryption key. The KEK is `OCM_MASTER_KEY` or `data/master.key` (mode 0600).
- Each sealed blob is bound to its site and purpose through the AAD, so blobs can't be swapped between sites.
- A database dump alone reveals no key.
- Keys never appear in the UI or the API. The only exception is per-card diversified keys inside Proxmark plans, which only `cards.issue` can see.
- For production, replace the KEK file with an HSM, TPM or OS keyring.

**Login and sessions:**
- Passwords: Argon2id, at least 10 characters. Failed logins are throttled per user and IP. Every login and failure is logged.
- Sessions: a signed cookie, `SameSite=Strict` and HttpOnly. In server mode the cookie is Secure and HSTS is on.
- Changing a password logs the user out of all other sessions.
- CSRF tokens are required on all form posts and on cookie-authenticated API writes.

**Headers:**
- Strict CSP: no inline scripts or styles, nothing from outside the app.
- `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.

**Domain rules:**
- Zone, door and profile numbers and AIDs are fixed once created, because cards and locks depend on them.
- Zones, doors and profiles that are still in use cannot be deleted.
- Bundle sequence numbers increase monotonically per site.
- Admin cards expire after at most 30 days.
- A blacklist entry stays only as long as the blocked card could still open something.

## Server mode

```bash
OCM_MODE=server OCM_DATA_DIR=/var/lib/ocmanager OCM_DATABASE_URL=postgresql+psycopg://… \
  ocm serve --host 127.0.0.1 --port 8243           # behind nginx/caddy with TLS
```

- Postgres needs `pip install -e '.[postgres]'`. SQLite works for small installations.
- **Encoder agent:** the server has no Proxmark3, so the one on your desk lends itself to the server. On the encoder PC (this repository plus the Proxmark3 client):

  ```bash
  python3 manager/agent.py --server https://manager.example.org --token ocm_…
  ```

  The token is an API token of **your** account (Account → API tokens; the account page shows the ready-made command and whether the agent is connected). Your card station then works exactly as locally and shows "Proxmark3 · *PC name*".
  - The PC only connects out (long poll over HTTPS): no open port, works behind NAT.
  - It runs only reader commands (`hf 14a info`, `hf mfdes …`) and refuses anything else.
  - Each operator's station uses that operator's agent.
  - Verified on the bench (2026-11-29): the real card read through the agent in 3.5 s.
- **Other encoders:** a manufacturer's programming device connects through a **card driver** plug-in (one method, 13 typed operations): [`docs/card-driver.md`](../docs/card-driver.md).
- Without an agent, card jobs can still be fetched through the API: `POST …/cards/{job}/plan {uid}`, then `POST …/cards/{job}/written`.

## Settings (environment, prefix `OCM_`)

| Variable | Default | Meaning |
|---|---|---|
| `MODE` | `local` | `local` binds to 127.0.0.1; `server` sets Secure cookies and HSTS |
| `DATA_DIR` | `./data` | Database, `master.key`, `session.key` |
| `DATABASE_URL` | SQLite in `DATA_DIR` | Any SQLAlchemy URL |
| `MASTER_KEY` | file | 32-byte hex KEK (instead of `master.key`) |
| `MODULES` | `*` | Comma list of modules to load |
| `PM3_PATH`, `PM3_PORT` | — | Local Proxmark3 encoder |
| `CARD_DRIVER` | — | Another encoder through a card-driver plug-in ([`docs/card-driver.md`](../docs/card-driver.md)) |
| `ALLOW_DEV_KEYS` | `true` | Allow importing the public bench test keys (set `false` in production) |

## Tests

```bash
.venv/bin/python -m pytest -q
```

## Next steps

- Lock event-log import, once it can be read from admin cards.
- Time-profile and TZ changes per lock.
- OIDC login for larger organisations.
- Scheduled backups (today: on demand, GUI or `ocm backup` from cron).
