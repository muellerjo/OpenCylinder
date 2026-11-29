# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Components are versioned independently (see `docs/versioning.md`); entries are
prefixed with the component: `fw`, `fwz`, `tools`, `hw`, `manager`, `spec`, `docs`, `ci`.

## [Unreleased]

### Added
- hw: **clutch test rig H3** (`hardware/mechanics/clutch-rig/`).
  - A 2× scale, 3D-printable model of option D1 (b): the clutch in the
    cylinder body, engaged by pulling a rod through the knob shaft.
  - Driven by an N20 motor with an M3 lead screw; yoke positions E / R / C / K
    with Hall sensor slot.
  - Parametric teeth (count, chamfer, depth); spring preload shims.
  - Both springs sit on the control rod: the return spring inside a cup behind
    the dog ring, the engage spring between cup and rod head. They are small
    standard springs (inner Ø ≥ 5, outer Ø ≤ 15 mm), not large ones around
    the shaft.
  - Control rod: an M4 threaded rod from any hardware store (`rod_d`).
  - Knob retention module (`retention.scad`) in two variants on one stub with
    a ring groove: **balls** (locking sleeve plus a keeper that holds the
    balls out until the stub is in) and **spring-loaded latch pins**. Both
    snap on without power and release only when pulled (motor, position K).
    The model checks that the balls can be released under load,
    engagement, clearances and spring pockets, and prints every spring
    length. Build guide with a 6-point measurement protocol.
  - Third retention variant: **bayonet** — fixed M4 lugs carry the load in
    the ring groove, the stub has two entry slots, spring latch pins hold
    the knob at the slot angle; removal only with the latch pins retracted,
    at the slot angle (as the U&Z manual describes).
  - All parts are closed solids and print without supports; small parts fit
    one 220 mm bed.
  - The model computes the spring force balance and refuses impossible
    combinations. **Finding:** the planned 1.5–2 mm rod travel leaves no
    workable spring pair; it needs to be about 3 mm (design plan §3.3).
  - Fits the common N20 lead-screw motors: M3 or M4 thread (`screw_m`),
    45 or 55 mm long (34 mm is too short). The motor mount, rod collar and
    nut pocket adapt.
  - Build guide with parts list, motor choice and an 8-point measurement
    protocol. Not printed yet.
  - Motor finding: an M3 screw moves 0.5 mm per turn. The slow N20 variants
    would take seconds; the rig needs about 1000 rpm, and the real lock's
    < 300 ms target needs more than 1200 rpm, a multi-start screw or less
    travel.
- **Building blocks for anyone who builds or ports the lock:**
  - `libopencylinder` 0.1: the lock's card decision as a C99 library (no
    heap, no OS, no dependencies). It covers the header checks, door and zone
    entries, time profiles incl. night shifts, POSIX time zones incl. the
    southern hemisphere, and Y2038-safe dates. Built with strict warnings, GCC
    and Clang, sanitizers, and also compiled as C++ (CI workflow
    `libopencylinder`).
  - Conformance vectors `conformance/decisions-v1` (43 cases, JSON + C
    header), generated from the reference; CI checks they are up to date.
    The C library and the bench firmware pass all 43.
  - manager: card drivers, a structured interface (13 typed operations) to
    connect any encoder through an entry point (`OCM_CARD_DRIVER`). The
    Proxmark3 is the reference driver; CI runs the whole manager suite through
    it as well.
  - `SECURITY.md` (private reporting, coordinated disclosure),
    `docs/threat-model.md` (incl. open risks such as relay attacks), and an
    SBOM (CycloneDX) per release tag (`tools/sbom.py`, workflow `sbom`).
  - README: section "Build your own" (reframed from "For lock manufacturers").
- README rewritten for newcomers.
  - Status up front.
  - "What is OpenCylinder?" in plain words.
  - Shared cards with screenshots and coloured notes.
  - A new **lock section**: what the lock checks (diagram), cards that carry
    updates, lock states, the hardware in the knob (OpenSCAD cutaway and
    drawings), safety.
  - "Try it in 2 minutes", a screenshot tour, an honest status table; the full
    checklist is folded away.
- fw/manager: **the lock opens a random-UID card** (bench, 2026-11-29).
  - New random ID on every tap; real UID via key 2 + GetCardUID.
  - OPEN in about 100 ms.
- manager: **backup code** for PIN cards (optional, ticked by default). It is a
  random 20-character code (100 bits, `XXXXX-XXXXX-XXXXX-XXXXX`), shown once
  with a print button.
  - It works everywhere instead of the PIN.
  - The info application (version 2, 64 bytes) stores the card key wrapped
    with it (AES key wrap, Argon2id KEK). The PIN itself is never stored.
  - A PIN change issues a new code. Version-1 cards keep working.
- manager: **random UID verified on a real DESFire EV3** (2026-11-29). The card
  answers with `08 …` random IDs; the manager finds the real UID through key 2
  of its own application and decodes the card completely.
  - Presence detection treats it as one card.
  - The privacy section now also shows on open cards, explaining why it needs
    a PIN: with the public factory key anyone could still read the real UID.
- manager: **encoder agent** for server installations.
  `python3 manager/agent.py --server URL --token ocm_…` (or `ocm agent`) lends
  the desk's Proxmark3 to that operator's card station.
  - It uses an outbound long poll (`/api/v1/agent/next`, `/result/{id}`) and
    runs only reader commands.
  - The agent's requests are read-only, so they never wait on the station's
    database lock.
  - The account page shows the ready-made command and the connection state.
  - Verified with the real card through the agent (3.5 s).
- manager: **database migrations** (Alembic).
  - Runs automatically on start: an empty database is stamped at head; an
    installation from before migrations is stamped with the baseline and then
    upgraded.
  - New tables are still simply created.
  - `ocm db status|upgrade|revision`; autogenerate never drops unknown tables.
  - `app.py` installs changed requirements once into `manager/.venv`.
  - Tested on a copy of a real pre-migration database.
- manager: **backup and restore**. The database goes into a .zip with a manifest
  (a consistent SQLite snapshot of the running manager); the key file is kept
  separately.
  - Platform page "Backup"; the key download needs the password; both are
    audited.
  - `ocm backup --out DIR --key-out DIR`, `ocm restore ZIP --key FILE [--check]`.
  - The restore checks the key fingerprint and that the key opens the site
    secrets, then moves the current data aside (never deletes it).
- manager: **identify card** in the card station.
  - "Prepare identify card" (free create, a free-write 64-byte file).
  - Tap it on any lock, read it, and click "Register this lock" (site and
    name).
  - A user card that also carries 4F4349 is flagged as "opens NO door".
- manager: Shared cards page.
  - It now mentions the backup code (a forgotten PIN is no longer final).
  - The card requirement is stated precisely: DESFire EV1 or newer, tested on
    EV3.
- manager: the startup message shows the real data directory (it always
  printed the default, also with `OCM_DATA_DIR`).
- manager: **shared cards, owned by their holder** — several independent
  organisations on one DESFire card, with no grants and no issuer in the middle.
  - Every organisation adds its site to any card by itself (free create, key
    settings 0x0F) and removes only its own application, authenticated with
    that application's own key (`deleteapp --appauth`, a Proxmark3 client
    patch in `tools/proxmark3/`). Foreign applications are refused.
  - **Optional holder PIN**, chosen per card in the card station (the
    organisation only sets the preselection, "suggest a PIN" by default). The
    card master key becomes Argon2id(PIN, salt) (t=3, 64 MiB); the salt and
    KDF parameters live in a free-read info application 4F434F, whose key is
    the same card key (`protocol/holder.py`). Erase, reset, PIN change and PIN
    removal need the PIN, at any manager.
  - Card tools: protect with a PIN, change, remove, reset (empty factory card);
    erase for open cards only.
  - **Optional random UID** (holder's PIN, irreversible, explicit confirmation).
    The manager finds the real UID via key 2 + `GetCardUID` of its own
    application (like the lock firmware), or with the holder's PIN for a
    new organisation. Presence polling treats a random ID as one card. Tested
    on the simulated card only.
  - The chip panel shows the protection: holder's PIN / open / closed (another
    system holds the card master key and forbids free create).
  - New sites get random application numbers, so independent organisations
    don't collide.
  - Tests: two separate installations on one simulated card, with and without
    PIN and random UID.
  - Bench-verified 2026-11-28 on a real DESFire EV3:
    1. Sara was written with a PIN (19 steps);
    2. a stranger could add his own application, but could not delete the
       hospital's application or erase the card;
    3. the manager refused to remove the stranger's application;
    4. a wrong PIN was refused; the right PIN reset the card to an empty
       factory card.
  - Fixes found on the bench: `hf mfdes getaids` silently authenticates with
    the factory key, so it failed on protected cards → always `--no-auth`.
    Restoring the factory card master key must be plain DES without a key
    version (2TDEA with version 00 caused integrity error 91 1E).
- manager: **DAM removed from the manager, on purpose.** DAM (Delegated
  Application Management) was built and verified on a real EV3: two
  organisations in DAM slots, and the lock opened. It is no longer used,
  because it makes one card issuer a party every other organisation depends
  on. The Shared cards page and the README explain the decision ("Why
  OpenCylinder does not use DAM"). `protocol/dam.py` and the example scripts
  stay; the grant tables of older databases are simply no longer used.
- README: "One card. Many organisations. No vendor." now leads the project page,
  with "The card belongs to its holder" and "Why OpenCylinder does not use DAM".
- manager: **card station** (`/t/<tenant>/reader`) replaces the separate inspector
  and job pages for everyday work.
  - It detects the card on the Proxmark3 by itself.
  - Left: what the card holds. Right: write a person card, a maintenance card or
    a lock card.
  - A user card is created next to other applications, or updated in place;
    only "Erase card" formats.
  - Safety: a write is refused when the card on the reader changed. A card
    reused for another person retires the old credential. Replacing a person's
    other card blacklists it. An admin card on a user card needs an explicit
    tick. A failed write rolls back every database change.
  - All steps run in one reader session (about 4 s including read-back). Person,
    lock and card-history pages link into the station with everything
    pre-selected. Covered by tests against a simulated DESFire card
    (`tests/fakecard.py`).
- manager: card station: each fact on the card on its own line (holder,
  credential + status, valid until, written, up to date, card UID, rights,
  opens now; for admin / commissioning cards: target, signature, sequence,
  issued, valid until, records), times in the site's local time. Write side:
  list of everyone who can get a card, most urgent first ("needs a new
  card", "no card yet", "card not written yet", "changed since written");
  the search filters it; the person on the current card is marked.
- manager: card station: application chips. Yours are blue (user / admin card of
  your site), OpenCylinder system applications are outlined, others grey, and a
  red "!" marks problems. A click jumps to the details and highlights them.
- manager: card station: a user card that also carries the site's admin or
  commissioning application now shows "opens NO door" (locks treat it as an
  admin card), with a one-click "Remove … so the card opens doors again".
  Found on the bench.
- manager: readable activity. Audit events are described as sentences with
  names looked up, e.g. "wrote a user card — Sara Yilmaz — credential 2001,
  3 entries onto card 04AA…", "blacklisted card 2001 of Sara Yilmaz — lost
  on the bus", "lock bench XIAO: commissioning → owned, door 4". They link to
  the person, lock or card job, and are coloured (written = green, failed /
  blacklisted = red).
  - Start page: a "prepared" card that was then written appears once.
  - Audit log: a "What happened" column, the raw event folded under
    "Details", and card reads hidden unless "show card reads" is ticked.
- manager: new logo "OC": an O (strong blue) lying over an interlocking C (light
  blue), reading O-C for OpenCylinder. It is used in the sidebar, the login and
  setup pages and the favicon (`static/logo.svg`); all screenshots were
  refreshed.
- manager: start page (`/t/<tenant>`, the OpenCylinder logo links to it).
  - Quick actions.
  - "Needs attention": people without a written card, locks waiting for
    confirmation, locks that don't know the latest blacklist / profile changes
    (changed after the last maintenance card), dev-key sites, empty sites.
  - One card per site with counts; latest activity (changes only).
  - The sites list moved to `/t/<tenant>/sites`.
- manager: card station: chip panel and raw data.
  - The chip panel shows UID, type, hardware/software version, memory and free
    bytes, production week and batch, the NXP originality check, card master
    key settings, ATQA/SAK/ATS, and the full raw reader output.
  - Each application also lists its files (type, communication mode, access
    rights, size) and shows the raw bytes as a hex dump.
- manager: card station: every read/write shows a progress box with a running
  timer and locks the station until done; "Write maintenance / lock card" stays
  visibly disabled until "put it on this user card anyway" is ticked.
- manager: fix — the "valid days" fields rejected the default 2 (min 0.1 with
  step 0.5); a test now checks every number field's default.
- manager: the Proxmark3 is shared safely between several manager processes
  on one PC (file lock), and one unreadable or truncated application no longer
  breaks the whole card read.
- manager: fix — Proxmark3 errors (stderr) are now kept in order with the
  command that caused them; appended at the end, they made the last step of a
  batch look failed (found on the bench).
- manager: fix — each installation has its own session cookie, so two
  managers on one PC (e.g. ports 8243 and 8250) no longer log each other out
  (HTTP 403).
- manager: card inspector "Card on the reader" (`/t/<tenant>/reader`, API
  `POST /api/v1/t/<tenant>/reader/inspect`). It reads the card on the Proxmark3
  in two batched client sessions and decodes user, admin, commissioning and
  identify applications. It flags cards that are out of date, blacklisted,
  foreign-keyed, stale, expired or have a bad signature, and lists the doors
  a card opens now.
- manager: `POST …/cards/{job}/write-local` (API for writing on this
  machine's reader); the Proxmark3 client in `~/proxmark3` or on PATH is
  found automatically in local mode.
- manager: bench-verified end to end on a DESFire EV3 and the XIAO lock.
  Decommission, commissioning, user card (OPEN), maintenance card (blacklist
  applied) and blacklisted user card (DENY), all written by the manager.
- ci: GitHub Actions per component with path filters — `firmware` (host
  tests + PlatformIO builds), `manager` (pytest, Python 3.11/3.13),
  `examples` (Python 3.10 standard library + dry-runs), `hardware` (OpenSCAD
  fit checks, coil footprint reproducible); `firmware/test/host/run_all.sh`.
- fw: ESP32 platform pinned (`espressif32 @ 6.13.0`, the version the bench
  lock is verified with) — unpinned, CI picked up 8.0.0 and the build failed;
  PlatformIO Core pinned to 6.2.0 in CI.
- examples: oldest supported Python is now 3.10 (3.9 is end-of-life and no
  longer available on GitHub's runners).
- hw: licence CERN-OHL-P-2.0 for the hardware design files (`hardware/LICENSE`);
  software stays MIT.
- manager: version in `manager/VERSION` (tag `manager-vX.Y.Z`).
- docs: README "Progress — done and open" checklist; versioning lists the
  manager and Zephyr firmware tags and the CI workflows.

### Fixed
- manager (reference decision) now follows the spec exactly; found by the new
  conformance vectors. No card written by the manager was affected: it writes
  only door and zone entries, at most 32.
  - Unknown entry types are ignored (they were treated as zones).
  - Cards may carry up to 64 entries (32 was the limit).
  - An access list shorter than `entry_count` is refused as malformed, even
    if an earlier entry would match.
- docs: `lifecycle-and-security.md` described the card master key as the
  organisation's; it belongs to the holder (PIN model).

## 2026-11-28 — first tagged baseline: `fw-v0.1.0`, `tools-v0.1.0`, `hw-v0.1.0`, `manager-v0.1.0`

Everything below was developed before the first tags and is contained in
them.

### Changed
- examples + manager: one implementation of the wire formats. The example
  scripts now import `manager/src/ocmanager/protocol` (via `_protocol.py`)
  instead of their own copies; output is unchanged (checked against
  recorded dry-runs). Manager tests pin the bytes with known-answer values
  recorded from the original scripts (`manager/tests/golden/`).

### Added
- manager: offline, multi-tenant web GUI — `python3 manager/app.py`, first-start
  setup in the browser (optional example hospital), sites/zones/doors/time
  profiles, people + roles + cards, blacklist, lock registry, user /
  maintenance / commissioning / reassign / decommission cards with Proxmark3
  plans, access matrix, audit log, API tokens; `--reset-password USER`;
  README with screenshots (`manager/docs/screenshots/`).
- repo: monorepo layout (`firmware/`, `tools/`, `hardware/`, `spec/`, `docs/`)
  and per-component versioning, all starting at `0.1.0`.
- fw: PlatformIO project for ESP32-C3 SuperMini and Seeed XIAO ESP32C3 dev
  boards; build-time version stamping (`FW_VERSION`, `FW_GIT`) and boot banner.
- fw: `desfire_auth` library — DESFire EV1 AES authentication behind the
  `IDesfireTransport` interface; verified on a real DESFire EV1 against
  Proxmark3 `hf mfdes auth`, incl. rejection of a wrong key.
- fw: phase 1 bring-up on XIAO ESP32C3 + ST25R3916 (M5Unit-NFC 0.1.2):
  card detection, `M5DesfireTransport` (native DESFire over ISO-DEP),
  `GetVersion`, AES auth on application `F51001`.
- fw: phase 2 bench lock (door 4 of the example hospital): site app
  `4F4331`, AES auth with the read key, encrypted `ReadData` (EV1 secure
  messaging, CMAC-chained IV, CRC32), card format v1 decision
  (`access_decision` lib), `IClock` + serial `time` command, retry on
  communication failures; boot self-test of AES-CMAC (RFC 4493) and CRC32.
  Verified on a DESFire EV1 for all bench cases (Sara open; Max no right;
  Eva blacklisted; Ben time-unknown and expired; Olga not at this time);
  host tests for the decision logic. Debug env `xiao-c3-debug` with NFC library logs.
- fw: time profiles (weekday mask, 2 intervals, past-midnight wrap) and site
  time zone as POSIX TZ rule incl. DST — verified against Python zoneinfo;
  spec/time-profiles.md.
- fw: rollback protection — high-water mark in NVS, time updates more than
  5 min earlier are refused.
- fw: random-UID support — key 2 + encrypted GetCardUID, testable on
  fixed-UID cards via `uidmode key2`.
- fw: bench actuator (GPIO, disengaged by default, 3 s window, hard limit).
- fw: RGB status LED (plain RGB, no standby current; open/deny/retry/
  time-unknown/error patterns, non-blocking PWM).
- spec: admin-card.md draft (separate admin application, TLV payload,
  anti-replay sequence, lock-unique transport key) — open decisions marked.
- examples + tools: clean DAM role separation — the card owner writes a grant
  file (`dam_setup.py --grant --out`), the site creates its application with
  only the grant and the DAM auth key (`write_test_card.py --dam SLOT
  --grant FILE`); Proxmark3 client patch `tools/proxmark3/` adds
  `--enck/--dammac` to `createdelegateapp`. Verified on a DESFire EV3.
- hw: knob electronics concept (`hardware/knob-electronics.md`) — the
  rotating knob decides the architecture (options A/B/C, recommendation A:
  everything in the outer knob), dimension budget (Ø 34 × 40 mm knob, Ø 28 mm
  boards, CR2/CR123A, clutch sleeve), antenna and board split; parametric
  13.56 MHz coil generator `hardware/antenna/gen_coil.py` (modified Wheeler)
  with a Ø 24 mm / 5-turn / ~1.0 µH KiCad footprint (not yet checked in KiCad).
- docs: production path — nRF54L15 decided; milestones M1–M7, platform
  port (RFAL, PSA Crypto + hardware key storage, Zephyr), power budget,
  shopping list (`docs/production-path.md`).
- examples: several independent sites on one card via DESFire EV2/EV3 DAM —
  `dam.py` (owner's grant: EncK, DAMMAC; verified against the Proxmark trace),
  `dam_setup.py` (DAM keys, grant), `write_test_card.py --dam SLOT`
  (delegated creation, no format), per-site dev keys in `site.json`
  (`sitekeys.py`), second example site `examples/ems-station/`. Verified on a
  DESFire EV3: one card with hospital + EMS applications; the lock reads only
  the application of the site it is commissioned for.
- fw: "no application for this site" shows the configured site AID.
- fw: rollback rule compares against the later of the high-water mark and
  the running clock (the mark is only written every 10 min, so old bundles
  could turn the clock back by up to 15 min); stale bundles may only move the
  clock forward. Verified on the bench.
- fw: **no keys in the firmware any more** — built-in dev site removed
  (`OC_DEV_BUILTIN_SITE`); a flashed lock starts FACTORY and gets site keys,
  door, zones and managed configuration only by commissioning; empty managed
  defaults (UTC, no profiles, no blacklist).
- fw: bench serial commands (time set, state factory, mgmt reset, log clear,
  uidmode) only with `OC_BENCH_COMMANDS`; new `xiao-c3-prod` env without
  them; `state owned` removed (OWNED only via commissioning).
- fw + examples: reassignment and decommissioning — targeted signed
  bundles with records 0x31 (new door / zones, stays OWNED) and 0x40
  (wipe site data -> FACTORY; device key pair, event log kept); records
  refused in untargeted bundles; sequence floor kept across decommission so
  old commissioning / decommission cards cannot be replayed; DECOM / REASS
  log events; `write_admin_card.py --reassign --door N` / `--decommission`;
  scripts take the lock from the site database (`--qr` optional). Verified on
  the bench incl. both replay refusals; firmware works unchanged on
  DESFire EV3 8K.
- docs: one card, one role — card check order documented.
- fw + examples: commissioning — FACTORY lock decrypts the ECIES record
  (ECDH P-256, HKDF-SHA256 per RFC 5869 with boot self-test, AES-128-GCM)
  with its device private key, verifies the bundle with the received site
  key, stores the site configuration (NVS) and applies the bundle's
  maintenance records → OWNED; built-in site constants replaced by the
  stored site configuration (dev site only as bench fallback);
  `write_commissioning_card.py` (commissioning application 4F434B, free
  read; site database locks.local.json, git-ignored).
- fw + examples: identify card — the lock writes its public identity into a
  free-access file (any state; never opens); chunked plain WriteData;
  `write_identify_card.py` sets up, reads and cross-checks against an
  engraved QR. Verified on the bench (OWNED and FACTORY, mismatch warning).
- fw: device identity — permanent ECDH P-256 device key pair generated on
  first boot (NVS), QR text `OC1:<device ID>:<compressed key>` in the banner
  and via `id`; lock states FACTORY (opens nothing) / OWNED; bench lock
  starts OWNED with the built-in dev site (`OC_DEV_BUILTIN_SITE`), `state
  factory|owned` to switch; SAR-ADC entropy source enabled so the RNG is
  truly random in the radio-less offline build.
- spec: commissioning redesigned — per-lock ECDH P-256 device key pair
  (permanent, public key as QR on the electronics module) replaces the
  secret transport key; ECIES commissioning record (AES-128-GCM, HKDF);
  lock states FACTORY/OWNED; targeted reassignment and decommission records;
  identify card; site database; recovery without paperwork.
- fw: device ID now in MAC byte order (matches esptool / USB serial);
  serial input ignores ANSI escape sequences (arrow keys); optional,
  git-ignored `platformio_local.ini` for a stable `/dev/serial/by-id/` port
  so the monitor reconnects after a reset.
- fw: local event log — 16-byte records (time, event number, type, reason
  code, door/zone or admin ID, credential or sequence) in a 64-entry NVS ring
  buffer; boot, open, deny (with reason), admin, time set, bench actions;
  serial `log` / `log clear`; `lib/eventlog` with host tests.
- fw + examples: maintenance admin card — signed management bundles
  (ECDSA P-256 over SHA-256, mbedTLS) with time sync, blacklist add/remove/
  replace (with expiry), time profiles and TZ, anti-replay sequence; state in
  NVS; `management` lib with host tests; `bundle.py`, `write_admin_card.py`
  (reuses the admin app — DESFire does not free memory on delete). Verified on
  the bench: apply, stale replay, blacklist + un-blacklist, bad signature,
  persistence across reset. Card errors with a status are refused at once
  (only no-response is retried).
- docs: online-architecture.md — update points, online doors, radio; firmware
  as board × variant, offline builds without radio code, remote unlock off by
  default.
- spec: admin card payload is a signed management bundle (ECDSA P-256, site
  key in the encoder, public key in locks), carrier-independent; admin-card
  design decisions recorded.
- fw: variant marking (`OC_VARIANT_*`), banner `0.1.0+<board>.<variant>`,
  compile guard against remote unlock in offline builds.
- fw + examples: per-card keys — read/issuer keys diversified with NXP
  AN10922 (M = UID || AID), boot self-test with the AN10922 example vector;
  `an10922.py` and `write_test_card.py` write diversified keys and verify
  them against the Proxmark's own `--kdf AN10922`.
- hw: first RF observation (brownout during AES at bad card angles).
- docs: README comparison with OSS Standard Offline (incl. key management
  and multi-site cards).
- spec: card format version 1 — 16-byte header (`format_version` first,
  `credential_id`, `valid_until`, `issued_at`) plus an access list of door and
  zone entries with time-profile references (scales to 65 535 doors / zones);
  separate issuer key and site read key (diversified per card) plus a UID
  key for random-UID cards; per-card diversified card master key;
  one application per site with a freely chosen AID (first nibble not `F`,
  per NXP AN10787), multi-site cards (EV2/EV3 DAM recommended); test site
  AID `4F4331`.
- examples: fictional hospital (doors, zones, time profiles, roles, users)
  with `check_access.py`, which encodes cards per format v1 and runs the
  lock decision logic; `write_test_card.py` sets up a DESFire dev card via
  Proxmark3 (app `4F4331`, 3 keys, files, record) and checks read-back and
  key separation — verified on a DESFire EV1.
- tools: Elatec TWN4 encoder driver and card inspection script.
- docs: commissioning, lifecycle & security (incl. reset policy), versioning.
- hw: clutch / actuator concept and prior-art pool.
