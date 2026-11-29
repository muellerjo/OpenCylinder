<p align="center">
  <img src="manager/src/ocmanager/web/static/logo.svg" width="96" alt="OpenCylinder logo">
</p>

<h1 align="center">OpenCylinder</h1>

<p align="center">
  <b>An open-source electronic door cylinder — lock, cards and management software — that you own end to end.</b><br>
  Your cards. Your keys. Your locks. Offline. No vendor, no cloud, no licence.
</p>

<p align="center">
  <a href="#-try-it-in-2-minutes">Try it</a> ·
  <a href="#-one-card-many-organisations">One card, many organisations</a> ·
  <a href="#-the-lock">The lock</a> ·
  <a href="#-a-tour-of-the-manager">Tour</a> ·
  <a href="#-honestly-what-works-today">What works today</a> ·
  <a href="#-build-your-own">Build your own</a> ·
  <a href="manager/README.md">Manager docs</a> ·
  <a href="spec/card-format.md">Card spec</a>
</p>

> [!WARNING]
> **Early development — not for a real door yet.** The card system and the
> management software work and are tested on real cards and a bench lock. The
> lock hardware (motor, clutch, housing, battery) is still being designed, and
> keys are not yet in hardware key storage. See
> [What works today](#-honestly-what-works-today) and [Security status](#security-status).

---

## What is OpenCylinder?

An electronic **Euro-profile cylinder** (the part of a door lock you put the key
into) that opens with a **contactless card** (MIFARE DESFire), plus everything
around it:

| | |
|---|---|
| 🔩 **The lock** | Reads the card, checks the access rights stored on it, and couples the knob. Works **offline**: no cable, no radio. |
| 🪪 **The cards** | Standard DESFire cards. The access rights live **on the card**, encrypted with **your** keys. |
| 🖥️ **The manager** | A web application on your own computer (or server): people, doors, time profiles, writing cards, commissioning locks. |

Everything — hardware, firmware, software, the card format — is open source.
Commercial systems keep the most important step for themselves: putting keys
into the lock. With OpenCylinder **you** do that, with your own tools
([why that matters](docs/commissioning.md)).

![The card station: put a card on the reader, see everything on it, write it](manager/docs/screenshots/15-station-pin.png)

---

## ⭐ One card. Many organisations.

**This is what OpenCylinder is about.** The hospital you work at, the EMS
station you volunteer for and your own front door can **each run their own
OpenCylinder** — completely separately, completely offline. You carry **one
card** for all of them.

```
              ┌──────────────── one DESFire card ────────────────┐
              │  Hospital      own keys  →  hospital doors       │
              │  EMS station   own keys  →  vehicle hall         │
              │  Home          own keys  →  your front door      │
              └──────────────────────────────────────────────────┘
   Hospital manager        EMS station manager        your manager
          └─────────── nothing is exchanged between them ──────────┘
```

> [!TIP]
> **Nobody has to be asked, nothing has to be exchanged.** Each organisation
> adds its own site to any card by itself — whoever handed the card out. No
> shared server, no shared keys, no contract, no vendor. The chip itself keeps
> the applications apart: nobody can read, change or forge another
> organisation's data.

### The card belongs to its holder

Not to an organisation, not to a vendor. The holder decides, per card:

| | Open card | 🔒 PIN card *(recommended)* |
|---|---|---|
| Any organisation adds its site | ✅ by itself | ✅ by itself |
| Read or change a site's data | only that site | only that site |
| Remove a site from the card | only that site | only that site |
| **Erase the whole card** | ⚠️ anyone with a reader | only with the **holder's PIN** — at any OpenCylinder manager |
| Forgotten PIN | — | the printed **backup code** works instead |
| **Random UID** (privacy, optional) | not offered — would hide nothing | the card can no longer be tracked by its serial number |

<details>
<summary><b>How the PIN works — and why no organisation keeps a master key</b></summary>

- The card's master key is computed **from the holder's PIN** (Argon2id, 64 MiB)
  and a random salt stored openly on the card. So *every* OpenCylinder manager
  can reset the card with the PIN, and *none* can without it.
- The optional **backup code** (20 characters, printed once) unlocks a copy of
  the card key stored on the card. The PIN itself is stored nowhere.
- **Random UID** makes the card answer every reader with a new random number.
  OpenCylinder locks and managers still recognise it through their own
  application. It is irreversible.
- Details: [`spec/card-format.md`](spec/card-format.md#the-card-belongs-to-its-holder-card-master-key).

</details>

> [!NOTE]
> **Verified on a real DESFire EV3** (2026-11-28/29):
> - A stranger with a reader could add his own application to a PIN card, but
>   could neither delete the hospital's application nor erase the card.
> - A wrong PIN was refused; the right PIN reset the card.
> - With random UID switched on, the manager still found the real card and
>   decoded it completely.

| Shared cards in the manager | Writing a card: the holder chooses PIN or open |
|---|---|
| ![Shared cards page](manager/docs/screenshots/14-sharing-top.png) | ![Card station with the PIN choice](manager/docs/screenshots/15-station-pin.png) |

### Why OpenCylinder does not use DAM

> [!IMPORTANT]
> DESFire EV2/EV3 cards also offer *Delegated Application Management* (DAM):
> one organisation — the **card issuer** — keeps control of the card and grants
> every other organisation a slot. We built it, verified it on a real card, and
> then **decided against it on purpose.**

| | With DAM | OpenCylinder |
|---|---|---|
| Who is in charge of the card? | the issuer — everyone else depends on it | **nobody but the holder** |
| Adding a site | only with the issuer's grant | any organisation, by itself |
| Issuer out of business or uncooperative | no new sites on its cards, ever | does not matter — there is none |
| Resetting the card | only the issuer | the holder, with the PIN, anywhere |
| Reading another organisation's data | impossible | impossible — the same |
| Someone fills the card with junk | prevented (memory quotas) | possible — a nuisance, not a security risk; the holder resets with the PIN |

DAM's only real advantage is protection against junk filling the memory.
Making every organisation depend on one issuer is a much higher price. The
DAM code stays in the repository for anyone who needs it
([`protocol/dam.py`](manager/src/ocmanager/protocol/dam.py),
[example scripts](examples/hospital/)); the manager doesn't use it, and its
*Shared cards* page explains this decision too.

---

## 🔩 The lock

The lock is the part you touch every day: hold your card to the knob, the
lock checks the card **by itself**, and the knob turns the bolt. No cable, no
network, no server to ask.

> [!NOTE]
> **Today the lock is a bench lock:** an ESP32-C3 with an ST25R3916 NFC reader,
> an RGB LED and a test output where the motor will go. It makes the **real
> decisions** described here, on real cards. The battery-powered lock in the
> knob (nRF54L15) is being designed — see [below](#the-hardware-everything-in-the-knob).

### What the lock checks — in about 100 ms

```mermaid
flowchart LR
    A([card held to the knob]) --> B{this site's<br>application?}
    B -- no --> X([❌ stays locked])
    B -- yes --> C{AES authentication<br>with the card's own key}
    C -- fails / copy / forgery --> X
    C -- ok --> D{valid until?<br>blacklisted?}
    D -- expired / blacklisted --> X
    D -- ok --> E{this door or zone,<br>at this time?}
    E -- no --> X
    E -- yes --> F([✅ clutch engages<br>knob turns the bolt])
    classDef ok fill:#d3f9d8,stroke:#2b8a3e,color:#111
    classDef no fill:#ffe3e3,stroke:#c92a2a,color:#111
    class F ok
    class X no
```

- **A copied card opens nothing.** Copying the serial number is useless: the
  lock and the card prove to each other that they know the same secret key
  (AES), and every card has its **own** key.
- **The rights are on the card,** encrypted: doors and zones, time profiles
  (e.g. "Mon–Fri 06–20"), an expiry date. The lock decides locally.
- **When the clock is uncertain** (e.g. after a battery change), the lock
  refuses cards that depend on time instead of guessing.

What the bench lock reports for a card with **random UID** (2026-11-29) — a
new random ID on every tap, and the lock still recognises it:

```
CARD  08B7584D  MIFARE DESFire 8K EV3
      real UID via key 2 + GetCardUID: 042EAE32A02290  (random ID card)
REC   credential 7002, format 1, 3 entries
OPEN  via zone 4  (102 ms)
      clutch engaged for 3000 ms
```

### Updates travel on cards

An offline lock gets its news from **cards you tap on it**, signed by your
site. A lock ignores anything not signed by the site it belongs to.

| Card | What it does |
|---|---|
| 🧰 **Maintenance card** | Blacklist (lost cards), time profiles, time zone and the clock — for every lock of a site. Signed; an older card can never undo a newer one. |
| 🔑 **Commissioning card** | Turns a **blank** lock into a lock of your site — encrypted to that one lock, useless for any other. |
| 🔁 **Reassignment card** | Moves a lock to another door or zones, without new keys. |
| ♻️ **Decommission card** | Makes the lock blank again (e.g. before handing it on). |
| 🔎 **Identify card** | Tap it on any lock: the lock writes down who it is, the manager registers it. Never opens a door. |

```mermaid
stateDiagram-v2
    direction LR
    [*] --> FACTORY: new lock
    FACTORY --> OWNED: commissioning card<br>(encrypted to this lock)
    OWNED --> OWNED: maintenance card<br>reassignment card
    OWNED --> FACTORY: decommission card<br>(signed by the site)
    OWNED --> FACTORY: hard reset<br>(cylinder removed, wipes keys)
    note right of FACTORY: blank — opens nothing,<br>belongs to nobody
    note right of OWNED: belongs to one site,<br>opens that site's cards
```

> [!TIP]
> **Nobody else can take over your lock.** A lock creates its own key pair at
> first start. Commissioning data is encrypted to exactly that lock, and from
> then on it only accepts cards signed by your site. There is no vendor master
> key and no "service mode". The only way back to blank without a card is a
> hard reset through internal contacts — with the cylinder taken out of the
> door — and that wipes all site keys.

### The hardware: everything in the knob

<table>
<tr>
<td width="44%"><img src="hardware/mechanics/knob-mockup/knob-cutaway.png" alt="Cutaway of the knob mock-up"></td>
<td>

The plan: **all electronics in the outer knob** (Ø 38 × 42 mm) — so the
cylinder body stays a normal, robust Euro-profile cylinder.

- antenna board behind a plastic cap, NFC reader and microcontroller
  (**nRF54L15**, very low power) on the main board;
- one **CR2 battery** and a micro gear motor beside it;
- the motor moves a **clutch**: only after a valid card does the outer knob
  turn the bolt.

*Cutaway of the [OpenSCAD mock-up](hardware/mechanics/knob-mockup/) — fit
checked, not printed yet.*

</td>
</tr>
</table>

| | Today: bench lock | Planned: battery lock |
|---|---|---|
| Microcontroller | ESP32-C3 (Seeed XIAO) | **nRF54L15** — [`docs/production-path.md`](docs/production-path.md) |
| NFC reader | ST25R3916 (M5Stack Unit NFC) | ST25R3916, antenna in the knob cap |
| Keys | in flash (development only) | hardware key storage |
| Power | USB | 1 × CR2, sleeps between cards |
| Actuator | test output + LED | motor + clutch, emergency power contacts |
| Radio | none | none (an optional online variant later) |

> [!IMPORTANT]
> **Safety comes first:** the **inside knob is always coupled**, so you can
> always leave. The outside knob turns freely until a valid card couples it,
> so forcing it does not move the bolt. Emergency power from outside is
> mandatory; a mechanical override for a dead lock is still open.

<details>
<summary><b>Drawings: one motor, four positions · where the clutch sits</b></summary>

One motor and a leadscrew do everything: couple the knob (valid card), release
the battery cover (battery-change right), release the knob (disassembly right).

![One motor, four positions](hardware/mechanics/knob-yoke-positions.svg)

Still to decide on a test rig: clutch in the knob or in the cylinder body. In
the body, a knob that is ripped off leaves nothing to turn the cam with. The
[test rig](hardware/mechanics/clutch-rig/) (2× scale, 3D-printable) is designed:

![Clutch in the cylinder body](hardware/mechanics/d1-clutch-in-body.svg)

Details: [`hardware/design-plan.md`](hardware/design-plan.md),
[`hardware/mechanics/clutch-design.md`](hardware/mechanics/clutch-design.md).

</details>

---

## 🚀 Try it in 2 minutes

You need **Python 3.11 or newer**. No hardware, no account, no internet.

```bash
git clone https://github.com/muellerjo/OpenCylinder.git
cd OpenCylinder
python3 manager/app.py          # then open http://127.0.0.1:8243
```

1. The browser asks you to **create your user**.
2. Keep **"load the example hospital"** ticked — a complete, fictional hospital
   with doors, zones, time profiles and people to play with.
3. Explore: the **start page** tells you what to do next.

> [!TIP]
> **Want to write real cards?** Add a [Proxmark3](https://github.com/RfidResearchGroup/proxmark3)
> (Iceman client in `~/proxmark3`, found automatically) and any **DESFire EV1
> or newer** card. Removing a single application from a shared card needs a
> small client patch: [`tools/proxmark3/`](tools/proxmark3/README.md).
> The bench lock is an ESP32-C3 with an ST25R3916 NFC reader: [`firmware/`](firmware/).

| First start | Start page: what needs doing |
|---|---|
| ![First-start setup](manager/docs/screenshots/01-setup.png) | ![Start page](manager/docs/screenshots/00-start.png) |

---

## 🧭 A tour of the manager

| | |
|---|---|
| 🪪 **Card station** — put a card on the reader: it is detected, explained line by line (holder, rights, doors it opens *now*, up to date?), and written and verified in about 4 seconds without erasing other organisations' data. | 🗺️ **Access matrix** — who opens which door at any time, computed with the lock's own decision logic *before* a card is written. |
| ![Card station](manager/docs/screenshots/12-station.png) | ![Access matrix](manager/docs/screenshots/03-access-matrix.png) |
| 👤 **People and roles** — role templates ("Nurse, ward 1") plus individual extras; lost cards go on the blacklist. | 🔐 **Locks** — commissioned by you with a card encrypted to that one lock; an **identify card** tells you which lock is which. |
| ![Person page](manager/docs/screenshots/05-person.png) | ![Lock page](manager/docs/screenshots/07-lock.png) |
| 💾 **Backup** — database and key file, kept apart; restore checks both first. | 🌙 **Dark mode**, multi-tenant, roles, audit log, API. |
| ![Backup page](manager/docs/screenshots/16-backup.png) | ![Dark mode](manager/docs/screenshots/10-dark.png) |

**More in the [manager documentation](manager/README.md)**, including:
- running it on a **server**, with the **encoder agent** that lends the
  Proxmark3 on your desk to the server;
- the `ocm` command line;
- security, updates and migrations.

---

## 🔧 Build your own

Everything you need to build, port or extend an OpenCylinder lock is in this
repository — **MIT licence, no membership, no NDA, no fees**.

| Building block | What it is | Status |
|---|---|---|
| [`libopencylinder`](libopencylinder/README.md) | the lock's card decision as a plain **C99 library** — no heap, no OS, no dependencies; the base for porting the lock to any microcontroller (next: our nRF54L15) | ✅ 0.1: decision, time zones, profiles · ⏳ maintenance cards, commissioning, DESFire session |
| [Conformance vectors](conformance/README.md) | 43 language-neutral test cases — every port of the lock must pass them | ✅ the C library and the bench firmware pass all of them |
| [Card drivers](docs/card-driver.md) | connect any card encoder to the manager: one method, 13 typed operations | ✅ the Proxmark3 is the reference driver |
| [Manager API](manager/README.md) | REST API (OpenAPI) for scripts and your own tools | ✅ |
| [Card format](spec/card-format.md) and [admin cards](spec/admin-card.md) | the contract between card, lock and software | ⚠️ draft — not frozen yet; every change of meaning bumps the card's `format_version` |
| [Hardware](hardware/) | knob mock-up, drawings, antenna generator — CERN-OHL-P-2.0 | 🚧 design phase |
| [Security policy](SECURITY.md) · [threat model](docs/threat-model.md) · [SBOM](docs/sbom.md) | private vulnerability reporting, known open risks, every third-party component | ✅ |

> [!TIP]
> Found a mistake, have an idea, built something? Open an issue — and for
> security problems use **Security → Report a vulnerability** on GitHub.

---

## 📋 Honestly: what works today

| Part | Status | Details |
|---|---|---|
| Card format, per-card keys, time profiles | ✅ works | [`spec/card-format.md`](spec/card-format.md) |
| Several organisations on one card, holder PIN, backup code | ✅ works, verified on a real DESFire EV3 | [above](#-one-card-many-organisations) |
| Random UID | ✅ verified on a real card — manager and lock | [log above](#what-the-lock-checks--in-about-100-ms) |
| Manager: people, doors, cards, locks, access matrix, backup, server mode | ✅ works, 94 automated tests | [`manager/`](manager/README.md) |
| Lock decision as a portable C library | ✅ 0.1, conformance-tested | [`libopencylinder/`](libopencylinder/README.md) |
| Signed maintenance cards, blacklist, lock commissioning | ✅ works on the bench lock | [`spec/admin-card.md`](spec/admin-card.md) (draft) |
| Bench lock (ESP32-C3 + ST25R3916, LED + test output) | ✅ makes real decisions | [The lock](#-the-lock), [`firmware/`](firmware/) |
| Production electronics (nRF54L15, low power, key storage) | 🚧 started — boards ordered, skeleton written | [`docs/production-path.md`](docs/production-path.md) |
| Motor, clutch, knob antenna, housing | 🚧 design phase | [`hardware/design-plan.md`](hardware/design-plan.md) |
| Mechanical emergency override, attack resistance | ❌ not yet | [Security status](#security-status) |
| Certification (EN 1303 / EN 15684) | ❌ not yet — a certified mechanical body is the realistic path | [`docs/lifecycle-and-security.md`](docs/lifecycle-and-security.md) |

<details>
<summary><b>The full progress checklist</b> (every item, with dates)</summary>

Status as of 2026-11-29. Ticked items are committed and, where hardware is
involved, verified on the bench.

**Card format and protocol** ([`spec/`](spec/))

- [x] Card format v1: header + door/zone access list, one application per site, 3 AES keys per site (issuer, read, UID) — [`card-format.md`](spec/card-format.md)
- [x] Per-card keys: NXP AN10922 diversification (M = UID ‖ AID)
- [x] Time profiles (2 intervals, night shifts) and a POSIX time-zone rule on the lock — [`time-profiles.md`](spec/time-profiles.md)
- [x] **Several independent organisations on one card**, no grants and no issuer: free create, each organisation removes only its own application (verified on a real EV3)
- [x] **The card belongs to its holder**: optional holder PIN (card master key = Argon2id(PIN, salt), salt in the info application 4F434F); erase, reset and PIN changes only with the PIN, at any manager — verified on a real EV3 (2026-11-28)
- [x] DAM built and verified on a real EV3, then **deliberately not used** by the manager — see [Why OpenCylinder does not use DAM](#why-opencylinder-does-not-use-dam)
- [x] Optional random UID per card (holder's PIN, irreversible); managers find the real UID via key 2 + GetCardUID — verified on a real EV3 (2026-11-29)
- [x] Optional printed backup code (100 bits) that works instead of the PIN; the card key is stored wrapped with it, the PIN never
- [x] The lock opens a random-UID user card: real UID via key 2 + GetCardUID, OPEN in ≈ 100 ms (bench, 2026-11-29)
- [x] Admin cards (draft spec): signed maintenance bundles (ECDSA P-256, monotonic sequence), blacklist add/remove/replace, time sync with rollback rule — [`admin-card.md`](spec/admin-card.md)
- [x] Commissioning encrypted to one lock (ECIES to the lock's own device key), identify card, reassignment (0x31), decommission (0x40)
- [ ] Event-log read-out via admin card (privacy rules first)
- [ ] Random-UID cards for admin cards (today: admin cards need a fixed UID)
- [ ] Revocation and updates carried by user cards (update points)
- [ ] Freeze the admin-card spec (today: draft)

**Firmware — ESP32-C3 bench lock** ([`firmware/`](firmware/))

- [x] Phase 1: card detection, ISO-DEP, DESFire AES authentication (cross-checked with a Proxmark3)
- [x] Phase 2: encrypted read, access decision, expiry, blacklist, time-unknown rule (door 4 of the example hospital)
- [x] Time profiles, TZ rule, rollback high-water mark; stale bundles may only move the clock forward
- [x] Maintenance bundles applied with signature and sequence checks; local event log (ring buffer)
- [x] Lock states FACTORY → OWNED: device key pair, identify card, commissioning, decommission, reassignment
- [x] No built-in keys: a lock gets keys only by commissioning; bench serial commands only in bench builds
- [x] RGB status LED, GPIO bench actuator, host tests for decision / bundles / event log
- [ ] Real actuator (motor + clutch) with fail-safe behaviour
- [ ] Keys in hardware key storage (moves to the nRF54L15, M3)

**Firmware — nRF54L15 production path** ([`docs/production-path.md`](docs/production-path.md))

- [x] Decision: nRF54L15, Zephyr; offline variant without radio code
- [x] Zephyr M1 skeleton for the Seeed XIAO nRF54L15 (written, not yet run — boards ordered)
- [ ] M1: ST25R3916 detects a card (ST RFAL on Zephyr)
- [ ] M2: portable libraries ported, same decisions as the ESP32 bench lock
- [ ] M3: PSA Crypto + hardware key storage; commissioning on the nRF54L15
- [ ] M4: low power (LPCD wake-up, sleep), measured with a current profiler
- [ ] M5: custom PCB rev A runs M2–M4
- [ ] M6: knob antenna + clutch prototype
- [ ] M7 (optional): online variant over Thread

**Tools and the manager** ([`examples/`](examples/hospital/), [`manager/`](manager/README.md))

- [x] Fictional example sites (hospital, EMS station) with an access-matrix script
- [x] Proxmark3 scripts: user cards, maintenance cards, commissioning, identify, reassign/decommission, DAM grants (example only)
- [x] Manager web GUI: sites, zones, doors, profiles, roles, people and cards, blacklist, lock registry, all card types, access matrix, audit log
- [x] Multi-tenant with roles (owner, admin, operator, auditor), API tokens, sealed site keys, one-command start with first-run setup
- [x] One implementation of the wire formats for scripts and GUI, pinned by known-answer tests
- [x] Card writing from the GUI verified on the bench (2026-11-28): decommission → FACTORY; commissioning → OWNED, door 4; user card → OPEN; maintenance card → blacklist applied; the same user card → DENY blacklisted
- [x] Start page: quick actions, "needs attention", site overview, latest activity
- [x] Card station: detects and explains every card; writes person, maintenance and lock cards in one reader session without erasing other applications; reused, lost and wrong cards are explicit choices
- [x] Shared cards in the GUI: holder PIN (protect, change, remove, reset), backup code, random UID, own-application removal
- [x] Identify card in the GUI: prepare it, tap it on a lock, read it, "Register this lock" with one click
- [x] Encoder agent for server installations — verified with the real card (2026-11-29)
- [x] Database migrations (Alembic), automatic on start; changed requirements install themselves
- [x] Backup/restore: database and key file kept separately; restore checks that the key opens the site keys and moves old data aside
- [x] Card drivers: a structured interface (13 typed operations) to connect any encoder; the Proxmark3 is the reference driver, and the whole test suite also runs through it
- [ ] OIDC login, scheduled backups
- [ ] Elatec TWN4 as encoder (today: card reading only, [`tools/encoder/`](tools/encoder/))

**Building blocks**

- [x] `libopencylinder` 0.1: the card decision in C99 (no heap, no OS), strict warnings, sanitizers, compiles as C++
- [x] Conformance vectors `decisions-v1` (43 cases); reference, C library and bench firmware agree on all of them
- [x] `SECURITY.md`, threat model, SBOM (CycloneDX) per release tag
- [ ] `libopencylinder`: signed bundles, commissioning, DESFire session, with a platform interface for crypto and key storage
- [ ] Conformance vectors for maintenance bundles and commissioning
- [ ] Freeze the card format and admin-card spec (1.0)

**Hardware** ([`hardware/`](hardware/))

- [x] Architecture: everything in the outer knob (antenna, reader, MCU, battery, motor) — [`knob-electronics.md`](hardware/knob-electronics.md)
- [x] Decided: knob Ø 38 × 42 mm, 1 × CR2; snap-in knob released by the motor only with a disassembly right; battery cover released with a battery-change right; emergency power mandatory — [`design-plan.md`](hardware/design-plan.md) §1
- [x] Knob mock-up in OpenSCAD with fit checks — [`mechanics/knob-mockup/`](hardware/mechanics/knob-mockup/)
- [x] NFC coil generator + KiCad footprint (Ø 24 mm, ≈ 1 µH; not yet checked in KiCad)
- [x] Prior-art analysis of a commercial knob cylinder (facts only)
- [ ] D1: clutch in the knob or in the body — decided by the clutch test rig (H3)
- [ ] D3: encapsulated, authenticated actuator for production
- [ ] D6/D7/D8: bare nRF54L15 chip, flat rev A bench board, Euro profile 30/30 — recommended, not yet confirmed
- [ ] H2: antenna test boards, tuning with a VNA, read range through the cap
- [x] H3 designed: clutch test rig (2× scale, OpenSCAD, printable without supports) with the four motor positions, parametric teeth and a spring force check — [`mechanics/clutch-rig/`](hardware/mechanics/clutch-rig/)
- [x] H3 knob retention designed in three variants on one stub with a ring groove: balls with locking sleeve and keeper, spring-loaded latch pins, and a bayonet (fixed lugs + entry slots + latch pins)
- [ ] H3 printed and measured: clutch (engage time and energy, tip to tip, release under torque, pulled-off knob) and retention (snap-on, pull-off, turning friction, release under load)
- [ ] H4–H6: rev A board, mock-up v2, rev B Ø 32 mm boards in the knob
- [ ] H7–H8: metal prototype, attack tests, encapsulated actuator
- [ ] Mechanical override for a dead battery or hung MCU

**Repository and process**

- [x] One repository, independently versioned components; first tags `fw-v0.1.0`, `tools-v0.1.0`, `hw-v0.1.0`, `manager-v0.1.0` — [`docs/versioning.md`](docs/versioning.md)
- [x] CI per component, triggered only by its own paths (firmware, manager, examples, hardware)
- [x] Licences: software MIT, hardware CERN-OHL-P-2.0
- [ ] `firmware-zephyr` in CI (needs the nRF Connect SDK)
- [ ] Release artifacts (firmware binaries per board × variant) built by CI

</details>

---

<details>
<summary><b>🆚 OpenCylinder compared with OSS Standard Offline</b></summary>

| | OSS-SO | OpenCylinder |
|---|---|---|
| Specification | sent on request (form); updated documents in the members' area; cost, NDA and licence terms not public · membership 650–5,000 €/year | public, MIT, in this repo ([`spec/`](spec/card-format.md)) |
| Key management | separate OSS standard: operator-generated keys (referring to BSI TL-03424), loaded with a Key Transport Card; technical details not public | public; key generation, card personalisation and lock commissioning run with open tools ([`docs/commissioning.md`](docs/commissioning.md)) |
| Lock commissioning / card tooling | vendor software | open tools in this repo; no membership, licence or vendor software |
| Several independent sites on one card | one application per site (details not public) | one DESFire application **per site** with its **own keys**; any organisation adds its site by itself ([above](#-one-card-many-organisations)) |
| Firmware | closed, vendor-specific | open source, auditable |
| If the vendor disappears | depends on the vendor | nothing to depend on — your keys + open tools |
| Locks of different brands | **yes — the main purpose** | no — OpenCylinder cards work with OpenCylinder locks only |
| Certified products | **yes** — certification programme since 2026, commercial cylinders with EN-rated mechanics | no — DIY, uncertified |
| Maturity | deployed industry standard, version 4.0 (2025-12) | early development |

**Choose OpenCylinder** if you want to own every layer, audit the code and
never depend on a vendor tool, licence or NDA. **Choose OSS-SO** if you need
certified hardware, mixed brands on one site, or an installer who supports it
today.

*OSS-SO facts as published by the OSS Association (checked 2026-11-29); the
specification itself is not public and was not read.*

</details>

<details>
<summary><b>🗂️ Repository layout</b></summary>

| Path | Content | Version |
|---|---|---|
| [`manager/`](manager/README.md) | **web application**: sites, doors, people, cards, locks — offline, multi-tenant | [`manager/VERSION`](manager/VERSION) |
| [`firmware/`](firmware/) | bench lock firmware (PlatformIO, ESP32-C3) | [`firmware/VERSION`](firmware/VERSION) |
| [`libopencylinder/`](libopencylinder/README.md) | the lock's card decision as a portable C99 library | 0.1 |
| [`conformance/`](conformance/README.md) | language-neutral test vectors for every implementation of the lock decision | `decisions-v1` |
| [`firmware-zephyr/`](firmware-zephyr/) | production firmware for the nRF54L15 (Zephyr; skeleton) | [`firmware-zephyr/VERSION`](firmware-zephyr/VERSION) |
| [`spec/`](spec/) | card format — the contract between lock and tools | `format_version` in the spec |
| [`examples/`](examples/hospital/) | a fictional hospital and EMS station, plus Proxmark3 scripts | — |
| [`tools/`](tools/) | encoder tools, Proxmark3 client patches | [`tools/VERSION`](tools/VERSION) |
| [`hardware/`](hardware/) | electronics and mechanics (CERN-OHL-P-2.0) | [`hardware/VERSION`](hardware/VERSION) |
| [`docs/`](docs/) | commissioning, lifecycle and security, versioning, production path | — |

Components are versioned independently — [`docs/versioning.md`](docs/versioning.md),
[`CHANGELOG.md`](CHANGELOG.md).

</details>

<details>
<summary><b>🛣️ Roadmap</b></summary>

- **Phase 1 — bring-up: ✅ done.** Card detection, DESFire over ISO-DEP, AES
  authentication against a real DESFire EV1, cross-checked with a Proxmark3.
- **Phase 2 — decision logic: ✅ bench done.** Encrypted read, access list,
  expiry, time profiles, blacklist — the bench lock plays door 4 of the
  [example hospital](examples/hospital/). Still open: a real actuator with
  fail-safe.
- **Phase 3 — tools: ✅ mostly done.** Admin cards, commissioning, card
  personalisation, shared cards, backup, server mode — in the
  [manager](manager/README.md).
- **Phase 4 — production hardware: 🚧 planning.** nRF54L15, hardware key
  storage, low power, knob antenna, clutch, housing
  ([`hardware/design-plan.md`](hardware/design-plan.md)).
- **Later — online (optional):** update points → online doors → radio
  variants, if ever.

</details>

---

## Security status

> [!CAUTION]
> **Do not protect anything real with OpenCylinder yet.** It is not
> production-secure until at least:
>
> 1. **Keys are not in plain flash** — hardware key storage on the production
>    microcontroller (or ESP32 flash encryption + secure boot during
>    development).
> 2. **A mechanical override exists** — a dead battery or a hung
>    microcontroller must never lock anyone out.
> 3. **The mechanics resist force** — the electronics are only as strong as the
>    cylinder body and clutch they sit in.
>
> Already done: the AES authentication was validated against a reference (a
> real DESFire EV1 and the Proxmark3), including the rejection of a wrong key.

Found a problem or have a question? Please open an issue.

## License

- **Software** (firmware, manager, tools, examples, scripts anywhere in the
  repo) and **documentation**: [MIT](LICENSE).
- **Hardware** (everything in [`hardware/`](hardware/) except scripts: PCB,
  antenna, mechanics, models, drawings): [CERN-OHL-P-2.0](hardware/LICENSE),
  the permissive CERN Open Hardware Licence. Like MIT it lets anyone build,
  change and sell the design; unlike MIT it is written for physical products.
