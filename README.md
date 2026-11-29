# OpenCylinder

Open source smart lock — hardware, firmware and software — for an electronic
Euro-profile cylinder that **you** own end to end: your cards, your keys, your
commissioning. Offline by default — no radio, no cloud, no vendor; online
components are optional additions ([`docs/online-architecture.md`](docs/online-architecture.md)).

> **Status: early development.** Nothing here is secure for a real door yet.
> See [Security status](#security-status).

## One card. Many organisations. No vendor.

**This is what OpenCylinder is about.** The hospital you work at, the EMS
station you volunteer for and your own front door can **each run their own
OpenCylinder**, entirely separately and entirely offline. You carry **one card**
for all of them.

```
                ┌───────────────── one DESFire EV2/EV3 card ─────────────────┐
                │  Hospital      own keys   → hospital doors                 │
                │  EMS station   own keys   → vehicle hall, station          │
                │  Home          own keys   → your front door                │
                └────────────────────────────────────────────────────────────┘
   Hospital manager          EMS station manager          your manager
   (own installation)        (own installation)           (own installation)
          └──────────── nothing is exchanged between them ─────────────┘
```

- **Separate systems, one card.** Each organisation writes its own application
  onto the card, with its own keys. None of them can read, change or forge
  another's application, and the chip itself enforces this.
- **Nothing to exchange, nobody to ask.** No shared server, no shared database,
  no shared keys, no grants, no network between the organisations.
  - Every organisation **adds its site to any card by itself**, whoever handed
    the card out.
  - The **application numbers** are chosen at random by each manager, so they
    don't collide.
- **No vendor and no issuer in the middle.** With commercial systems, a second
  organisation on the same card means the same vendor, a licence, or a second
  card. With OpenCylinder, anyone can run their own site, now and in 20 years,
  and no organisation depends on another one.

### The card belongs to its holder

The chip's own rules do the work (DESFire *free create*, card key settings
`0x0F`):

| | open card | 🔒 PIN card (recommended) |
|---|---|---|
| Add a site | any organisation, by itself | any organisation, by itself |
| Read / change a site's data | only that site | only that site |
| Remove a site's application | only that site (with its own key) | only that site (with its own key) |
| Erase the whole card | **anyone with a reader** | only with the **holder's PIN**, at any manager |
| Change / remove the PIN, random UID | — | only with the holder's PIN |
| Forgotten PIN | — | the printed backup code works instead; without it the card keeps working everywhere, it just can never be erased |

- **The PIN is optional.** The holder decides for each card in the card
  station; the organisation only sets what is preselected.
- **Nobody keeps a master key.** The card master key is derived from the
  holder's PIN (Argon2id, 64 MiB) with a random salt that lives in a small,
  freely readable info application on the card. So *every* OpenCylinder
  manager can reset the card with the PIN, and none can without it.
- **Optional backup code:** a printed 20-character code that works instead of
  the PIN, so a forgotten PIN is not the end of the card.
- **Optional random UID** (privacy, irreversible): the card answers every
  reader with a new random ID, so it can't be tracked by its UID. OpenCylinder
  locks and managers still find the real UID through their own application;
  a new organisation needs the holder's PIN once to add its site. Verified on
  a real EV3.

**Verified on a real DESFire EV3** (2026-11-28): a card written with a PIN; a
stranger could add his own application, but neither delete the hospital's
application nor erase the card; a wrong PIN was refused; the right PIN reset
the card to an empty factory card at the manager.

### Why OpenCylinder does not use DAM

DESFire EV2/EV3 also offers *Delegated Application Management* (DAM): one
organisation, the **card issuer**, keeps the card master key and hands every
other organisation a signed slot with a memory quota. We built it, verified
it on a real card, and then **decided against it**:

- **DAM puts an issuer in the middle.** Every other organisation needs its
  grant to join. If the issuer goes out of business, stops cooperating or
  loses its keys, no new site can ever be added to its cards. That is exactly
  the kind of dependency OpenCylinder exists to avoid.
- **Only the issuer can reset a DAM card.** With OpenCylinder the holder can,
  with the PIN, at any manager.
- **The issuer has keys to guard forever**, for every card it ever handed out.
- **What DAM protects better is only the memory.** Without quotas, someone
  holding the card to a reader could fill it with junk applications. That is
  a nuisance, not a security problem: nobody can read, change or open a door
  with someone else's application. The holder cleans up with the PIN (reset),
  and each site writes its card again.
- **Reading other organisations' data is impossible either way.** DAM adds no
  protection there.

The DAM protocol code stays in the repository for anyone who needs it
([`protocol/dam.py`](manager/src/ocmanager/protocol/dam.py), the
[hospital example scripts](examples/hospital/)). The manager doesn't use it,
and the manager's *Shared cards* page explains the same decision.

[More about shared cards](manager/README.md#shared-cards) ·
[the card-format spec](spec/card-format.md#multiple-sites-on-one-card)

![Shared cards in the manager](manager/docs/screenshots/14-sharing.png)

## Try it — the manager GUI

```bash
python3 manager/app.py        # then open http://127.0.0.1:8243
```

That's the whole installation. On first start you choose a user and password
and can load a complete fictional example hospital with doors, people and
roles to play with. Everything runs on your own computer: **no cloud, no
account, no internet**.

![OpenCylinder Manager: card station with a real card](manager/docs/screenshots/12-station.png)

**What you get:**

- 🤝 **Shared cards, owned by their holder.**
  - Several independent organisations on one card, each with its own keys and
    its own installation (see above). Nobody to ask, nothing to exchange.
  - Optional holder PIN: without it nobody can erase the card. Optional random
    UID for privacy.
- 🪪 **Card station.**
  - **Reading:** put a card on the Proxmark3 and the manager detects it by
    itself. It shows the chip, the free memory, the genuine-NXP check and
    every application on the card. A user card shows its holder, rights,
    expiry, whether it is up to date or blacklisted, and the doors it opens
    *right now*.
  - **Writing:** pick a person and click **Write**. The card is written, read
    back and verified in about 4 seconds, without erasing other sites'
    applications.
- 🧭 **Start page that tells you what to do next.** People still without a
  card, locks waiting for confirmation, and locks that don't know the latest
  blacklist yet. Each comes with a button to fix it.
- 🔐 **Locks commissioned by you, not a vendor.** One card per lock, encrypted
  to that lock's own key; maintenance cards carry the blacklist, time profiles
  and time, signed by your site.
- ▦ **Access matrix.** Who opens which door at any time, computed with the
  lock's own decision logic on the real card bytes, before a single card is
  written.
- 🏢 **Multi-tenant and auditable.** Several organisations in one
  installation, strictly separated. Roles (owner, admin, operator, auditor),
  an audit log, API tokens. Site keys are sealed and never shown.
- 🖥️ **Local or on a server.** On a server, the **encoder agent** lends the
  Proxmark3 on your desk to your card station (no open port on your PC).
- 💾 **Backup and updates without fear.** Database backup and key file, kept
  apart; restore checks both first. Schema migrations run by themselves on
  start.
- 🔎 **Identify card.** Tap it on any lock, read it in the station, and
  register the lock with one click.

| Start page | Access matrix |
|---|---|
| ![Start page](manager/docs/screenshots/00-start.png) | ![Access matrix](manager/docs/screenshots/03-access-matrix.png) |

More in [`manager/`](manager/README.md). It was verified end to end on real
hardware: every card from the manager, every answer from the lock.

## Why

Commercial electronic cylinders open (at best) the *read* side — how a lock
reads a card — but never the *provisioning* side: injecting keys into the
lock's secure storage. That step stays locked to the vendor's tool, cards and
credentials. OpenCylinder owns that step: your own admin card, your own
management/encoder tool, your own site key
([`docs/commissioning.md`](docs/commissioning.md)).

## OpenCylinder vs. OSS Standard Offline

[OSS Standard Offline (OSS-SO)](https://www.oss-association.com/oss-standards/standard-offline-by-oss/)
is the established industry standard for offline, data-on-card access
control: it defines the card data layout so that locks of different brands
read and interpret the same card. It solves a different problem than
OpenCylinder — **interoperability between vendors** rather than **owning
the whole system** — so neither is better across the board.

| | OSS-SO | OpenCylinder |
|---|---|---|
| Specification | members-only (membership 650–5,000 €/year) or on request | public, MIT, in this repo ([`spec/`](spec/card-format.md)) |
| Key management | separate OSS key-management standard: operator-generated keys (per BSI-TL 03424), loaded via a key transport card; spec members-only | public; every step — key generation, card personalisation, lock commissioning — runs with open tools ([`docs/commissioning.md`](docs/commissioning.md)) |
| Lock commissioning / card tooling | vendor software | open tools in this repo; no membership, licence or vendor software |
| Multiple independent sites on one card | card data can be split into "sites" (details not public) | one DESFire application **per site** with its **own keys** — home, hospital, EMS station, workshop on one card, cryptographically separated; any admin can set up a site ([`spec/card-format.md`](spec/card-format.md#multiple-sites-on-one-card)) |
| Firmware | closed, vendor-specific | open source, auditable, reproducible builds |
| Recovery if the vendor disappears | depends on the vendor | nothing to depend on — escrowed keys + open tools |
| Multi-vendor interoperability | **yes — the main purpose** | no — OpenCylinder cards work with OpenCylinder locks only |
| Certified products | **yes** — certification programme (2026), commercial cylinders with EN-rated mechanics | no — DIY, uncertified |
| Maturity | deployed industry standard | early development |

**Where OpenCylinder is the better choice:** you want to own every layer —
read *and* provisioning side — audit the code, and never depend on a vendor
tool, licence or NDA. OSS-SO opens how a lock *reads* a card and is working
towards operator-held keys, but its specifications and tooling stay with
members and vendors. With OpenCylinder, every operator — a household, a
hospital, a volunteer EMS station — can run their **own** site with their
**own** keys, side by side on the same card, without asking anyone.

**Where OSS-SO is the better choice:** you need certified hardware, mixed
brands on one site, or a system an installer can support today.

*OSS-SO facts as published by the OSS Association on its
[OSS-SO](https://www.oss-association.com/oss-standards/standard-offline-by-oss/) and
[key management](https://www.oss-association.com/oss-standards/standard-key-management-by-oss/)
pages (checked 2026-11); the specifications themselves are not public, so
details beyond the public pages are not compared here.*

## How it works

```
 DESFire card ──► ST25R3916 NFC frontend ──► MCU
                                             │ desfire_auth: AES mutual auth
                                             │   (a cloned UID opens nothing)
                                             │ read access record (data-on-card)
                                             │ valid? this door? not blacklisted?
                                             ▼
                                   motor + worm → dog clutch → outer knob drives cam
```

- **Cards:** MIFARE DESFire with an OpenCylinder application and AES key
  ([`spec/card-format.md`](spec/card-format.md)).
- **Offline by design:** blacklist updates, time sync and commissioning travel
  on the admin card — no radio means no remote attack surface
  ([`docs/lifecycle-and-security.md`](docs/lifecycle-and-security.md)).
- **Online optional:** all management data is a *signed bundle*, so the same
  data can later also arrive via online update points, online doors or radio
  — the lock verifies the signature, never the carrier. Firmware is built per
  **board × variant** (`xiao-c3-offline`, …); offline builds contain no radio
  code.
- **Mechanics:** outer knob freewheels by default; the clutch couples it to the
  cam only after a valid card. Inner knob is always coupled (free egress)
  ([`hardware/mechanics/clutch-design.md`](hardware/mechanics/clutch-design.md)).

## Repository layout

| Path        | Content | Version |
|-------------|---------|---------|
| `firmware/` | lock firmware (PlatformIO; ESP32-C3 for development) | [`firmware/VERSION`](firmware/VERSION) |
| `manager/`  | **web GUI**: sites, doors, people, cards, locks, signed admin cards — offline, multi-tenant ([start](manager/README.md)) | [`manager/VERSION`](manager/VERSION) |
| `firmware-zephyr/` | production firmware for the nRF54L15 (Zephyr; skeleton, milestone M1) | [`firmware-zephyr/VERSION`](firmware-zephyr/VERSION) |
| `tools/`    | desktop encoder / management tools (Python, Elatec TWN4) | [`tools/VERSION`](tools/VERSION) |
| `hardware/` | electronics and mechanics (licence: CERN-OHL-P-2.0) | [`hardware/VERSION`](hardware/VERSION) |
| `spec/`     | card format — the contract between firmware and tools | `format_version` in the spec |
| `docs/`     | commissioning, lifecycle & security, versioning | — |
| `examples/` | worked examples, e.g. a [fictional hospital](examples/hospital/) to play with the card format | — |

Components are versioned independently — see
[`docs/versioning.md`](docs/versioning.md) and [`CHANGELOG.md`](CHANGELOG.md).

## Hardware path

| Stage | MCU | NFC |
|-------|-----|-----|
| Development | ESP32-C3 (SuperMini / Seeed XIAO) | ST25R3916 (M5Stack Unit NFC) |
| Battery device | **nRF54L15** (decided 2026-11-27; offline variant without radio code, optional online variant) — [`docs/production-path.md`](docs/production-path.md) | ST25R3916 |

Firmware is layered (e.g. `IDesfireTransport`, portable mbedTLS) so the port
swaps transport and crypto backends, not the logic.

## Roadmap

- **Phase 1 — bring-up: ✅ done.** Card detection, native DESFire over ISO-DEP,
  AES authentication against a real DESFire EV1 — all cross-checked with a
  Proxmark3.
- **Phase 2 — decision logic: ✅ bench done.** Encrypted read, door/zone
  access list, expiry, time profiles, blacklist, time-unknown rule — the XIAO
  plays a door of the [example hospital](examples/hospital/). Still open: a real
  actuator with fail-safe.
- **Phase 3 — tools: 🚧 in progress.** Admin cards, commissioning and card
  personalisation work as scripts and in the [manager GUI](manager/README.md).
- **Phase 4 — production hardware: 🚧 planning.** nRF54L15, hardware key
  storage, low power, knob antenna, clutch, housing
  ([`hardware/design-plan.md`](hardware/design-plan.md)).
- **Later — online (optional):** update points (online readers writing bundles
  onto user cards) → online doors → radio variants, if ever.

## Progress — done and open

Status as of 2026-11-28. Ticked items are committed and, where hardware is
involved, verified on the bench. Details live in the linked documents.

### Card format and protocol ([`spec/`](spec/))

- [x] Card format v1: header + door/zone access list, one application per site, 3 AES keys per site (issuer, read, UID) — [`card-format.md`](spec/card-format.md)
- [x] Per-card keys: NXP AN10922 diversification (M = UID ‖ AID)
- [x] Time profiles (2 intervals, night shifts) and a POSIX time-zone rule on the lock — [`time-profiles.md`](spec/time-profiles.md)
- [x] **Several independent organisations on one card**, no grants and no issuer: free create, each organisation removes only its own application (verified on a real EV3)
- [x] **The card belongs to its holder**: optional holder PIN (card master key = Argon2id(PIN, salt), salt in the info application 4F434F); erase, reset and PIN changes only with the PIN, at any manager — verified on a real EV3 (2026-11-28)
- [x] DAM (Delegated Application Management) built and verified on a real EV3, then **deliberately not used** by the manager — see [Why OpenCylinder does not use DAM](#why-opencylinder-does-not-use-dam)
- [x] Optional random UID per card (holder's PIN, irreversible); managers find the real UID via key 2 + GetCardUID — verified on a real EV3 (2026-11-29)
- [x] Optional printed backup code (100 bits) that works instead of the PIN; the card key is stored wrapped with it, the PIN never
- [ ] Lock opens a random-UID user card (firmware path exists; bench tap pending)
- [x] Admin cards (draft spec): signed maintenance bundles (ECDSA P-256, monotonic sequence), blacklist add/remove/replace, time sync with rollback rule — [`admin-card.md`](spec/admin-card.md)
- [x] Commissioning encrypted to one lock (ECIES to the lock's own device key), identify card, reassignment (0x31), decommission (0x40)
- [ ] Event-log read-out via admin card (privacy rules first)
- [ ] Random-UID cards for admin cards (today: admin cards need a fixed UID)
- [ ] Revocation and updates carried by user cards (update points)
- [ ] Freeze the admin-card spec (today: draft)

### Firmware — ESP32-C3 bench lock ([`firmware/`](firmware/))

- [x] Phase 1: card detection, ISO-DEP, DESFire AES authentication (cross-checked with a Proxmark3)
- [x] Phase 2: encrypted read, access decision, expiry, blacklist, time-unknown rule (door 4 of the example hospital)
- [x] Time profiles, TZ rule, rollback high-water mark; stale bundles may only move the clock forward
- [x] Maintenance bundles applied with signature and sequence checks; local event log (ring buffer)
- [x] Lock states FACTORY → OWNED: device key pair, identify card, commissioning, decommission, reassignment
- [x] No built-in keys: a lock gets keys only by commissioning; bench serial commands only in bench builds
- [x] RGB status LED, GPIO bench actuator, host tests for decision / bundles / event log
- [ ] Real actuator (motor + clutch) with fail-safe behaviour
- [ ] Keys in hardware key storage (moves to the nRF54L15, M3)

### Firmware — nRF54L15 production path ([`docs/production-path.md`](docs/production-path.md))

- [x] Decision: nRF54L15, Zephyr; offline variant without radio code
- [x] Zephyr M1 skeleton for the Seeed XIAO nRF54L15 (written, not yet run — boards ordered)
- [ ] M1: ST25R3916 detects a card (ST RFAL on Zephyr)
- [ ] M2: portable libraries ported, same decisions as the ESP32 bench lock
- [ ] M3: PSA Crypto + hardware key storage; commissioning on the nRF54L15
- [ ] M4: low power (LPCD wake-up, sleep), measured with a current profiler
- [ ] M5: custom PCB rev A runs M2–M4
- [ ] M6: knob antenna + clutch prototype
- [ ] M7 (optional): online variant over Thread

### Tools and the manager GUI ([`examples/`](examples/hospital/), [`manager/`](manager/README.md))

- [x] Fictional example sites (hospital, EMS station) with an access-matrix script
- [x] Proxmark3 scripts: user cards, maintenance cards, commissioning, identify, reassign/decommission, DAM grants (example only)
- [x] Manager web GUI: sites, zones, doors, profiles, roles, people and cards, blacklist, lock registry, all card types, access matrix, audit log
- [x] Multi-tenant with roles (owner, admin, operator, auditor), API tokens, sealed site keys, one-command start with first-run setup
- [x] One implementation of the wire formats for scripts and GUI, pinned by known-answer tests
- [x] Card writing from the GUI verified on the bench (2026-11-28). The manager wrote every card onto a DESFire EV3, and the lock answered each one:
  1. decommission → FACTORY;
  2. commissioning → OWNED, door 4;
  3. user card → OPEN;
  4. maintenance card → blacklist applied;
  5. the same user card → DENY blacklisted.
- [x] Start page: quick actions, "needs attention" (missing cards, unconfirmed locks, locks behind on blacklist/profiles), site overview, latest activity
- [x] Card station: one page to read and write the card on the reader.
  - Detects cards by itself and explains every card: out of date, blacklisted, stale or wrongly signed.
  - Writes person, maintenance and lock cards in one reader session, without erasing other applications.
  - Handles a reused card, a replaced lost card and a wrong card on the reader as explicit choices.
- [x] Encoder agent for server installations: `python3 manager/agent.py --server … --token …` lends the desk's Proxmark3 to the server's card station (outbound long poll, reader commands only) — verified with the real card (2026-11-29)
- [x] Shared cards in the GUI: holder PIN (protect, change, remove, reset), random UID, own-application removal
- [x] Identify card in the GUI: prepare it, tap it on a lock, read it, "Register this lock" with one click
- [x] Database migrations (Alembic): automatic on start, `ocm db status|upgrade|revision`; changed requirements install themselves
- [x] Backup/restore: database (.zip) and key file, kept separately; restore checks that the key opens the site keys and moves old data aside
- [ ] OIDC login, scheduled backups
- [ ] Elatec TWN4 as encoder (today: card reading only, [`tools/encoder/`](tools/encoder/))

### Hardware ([`hardware/`](hardware/))

- [x] Architecture: everything in the outer knob (antenna, reader, MCU, battery, motor) — [`knob-electronics.md`](hardware/knob-electronics.md)
- [x] Decided: knob Ø 38 × 42 mm, 1 × CR2; snap-in knob released by the motor only with a disassembly right; battery cover released with a battery-change right; emergency power mandatory — [`design-plan.md`](hardware/design-plan.md) §1
- [x] Knob mock-up in OpenSCAD with fit checks — [`mechanics/knob-mockup/`](hardware/mechanics/knob-mockup/)
- [x] NFC coil generator + KiCad footprint (Ø 24 mm, ≈ 1 µH; not yet checked in KiCad)
- [x] Prior-art analysis of a commercial knob cylinder (facts only)
- [ ] D1: clutch in the knob or in the body — decided by the clutch test rig (H3)
- [ ] D3: encapsulated, authenticated actuator for production
- [ ] D6/D7/D8: bare nRF54L15 chip, flat rev A bench board, Euro profile 30/30 — recommended, not yet confirmed
- [ ] H2: antenna test boards, tuning with a VNA, read range through the cap
- [ ] H3: clutch test rig (2× scale) with the four motor positions
- [ ] H4–H6: rev A board, mock-up v2, rev B Ø 32 mm boards in the knob
- [ ] H7–H8: metal prototype, attack tests, encapsulated actuator
- [ ] Mechanical override for a dead battery or hung MCU

### Repository and process

- [x] One repository, independently versioned components; first tags `fw-v0.1.0`, `tools-v0.1.0`, `hw-v0.1.0`, `manager-v0.1.0` — [`docs/versioning.md`](docs/versioning.md)
- [x] CI per component, triggered only by its own paths (firmware, manager, examples, hardware)
- [x] Licences: software MIT, hardware CERN-OHL-P-2.0
- [ ] `firmware-zephyr` in CI (needs the nRF Connect SDK)
- [ ] Release artifacts (firmware binaries per board × variant) built by CI

## Security status

Not production-secure until at least:

1. **Keys are not in plain flash** — hardware key storage on the production MCU
   (or ESP32 flash encryption + secure boot during development).
2. ~~**The AES auth is validated against a reference**~~ — ✅ done: verified on
   a real DESFire EV1 against Proxmark3 `hf mfdes auth`, including rejection of
   a wrong key.
3. **A mechanical override exists** — a dead battery or hung MCU must never
   lock anyone out.
4. **The mechanics resist force** — the electronics are only as strong as the
   cylinder body and clutch they sit in.

## License

- **Software** (firmware, manager, tools, examples, scripts anywhere in the
  repo): [MIT](LICENSE).
- **Hardware** (everything in [`hardware/`](hardware/) except scripts:
  PCB, antenna, mechanics, OpenSCAD models, drawings):
  [CERN-OHL-P-2.0](hardware/LICENSE), the permissive CERN Open Hardware
  Licence. Like MIT, it lets anyone build, change and sell the design. Unlike
  MIT, it is written for physical products.
- **Documentation and specs**: MIT, like the software.
