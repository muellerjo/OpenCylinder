# Card format — OpenCylinder DESFire application

**Current format version: 1** (not yet issued on any card)

This is the OpenCylinder-owned card layout. Nothing external depends on it, so
it can evolve — but every change that alters how a record is interpreted must
bump `format_version` (see [Versioning rules](#versioning-rules)).

Design goal: scale from a single front door to sites with thousands of doors
(e.g. a hospital) **without** the card growing with the size of the site. The
card carries a short **access list** of doors and zones; each lock knows its
own door ID and the zones it belongs to.

## Application

- **One application per site.** Every site (a home, a hospital, an EMS
  station, a workshop …) has its own DESFire application with its own keys;
  see [Multiple sites on one card](#multiple-sites-on-one-card).
- **AID (site AID):** freely chosen by each site at setup — 3 bytes, sent to
  the card LSB-first. Rules:
  - first nibble **not `F`** — AIDs `Fxxxxx` are reserved for NXP MAD-mapped
    application codes (AN10787 §3.10) that are assigned by a registration
    office; e.g. `F51001` would decode to MAD code `0x5100`, cluster
    "access control & security";
  - not `000000` (card master level), not `FFFFFF` (MAD3 issuer info);
  - recommended: choose it at random from `000001`–`EFFFFF` (~15.7 million
    values). The encoder checks the card's application list before creating
    the app and refuses on a collision.
- **Test site:** `4F 43 31` ("OC1" in ASCII) is reserved for development and
  bench tests — never for a real site.
- **Keys:** 3 AES-128 application keys with separated roles (the number of
  keys is fixed when the application is created, so all three exist from
  format 1 on):

  | Key | Name | Held by | Used for | Per card? |
  |----:|------|---------|----------|-----------|
  | 0 | **issuer key** (application master key) | encoder / management tool only | creating, writing and changing the card | diversified |
  | 1 | **site read key** | every lock (secure storage) and the encoder | authenticating and reading at the door | diversified |
  | 2 | **UID key** | every lock and the encoder | only `GetCardUID` on random-UID cards; **no** file rights | site-wide, not diversified |

  A lock never holds the key that can **modify** a genuine card. Keys 0 and 1
  are **diversified per card** with NXP AN10922 (AES-128), so a key
  extracted from one card does not open the rest of the population.
  Diversification input, exactly: **M = UID (7 bytes) ‖ AID (3 bytes, LSB
  first as on the wire)**, no system identifier. Example: UID
  `04 37 94 DA BB 75 80`, AID `4F4331` → M = `04 37 94 DA BB 75 80 31 43 4F`
  (same as Proxmark3 `--kdf AN10922 -i 043794DABB758031434F`).
  Key 2 cannot be diversified (it is needed *before* the real UID is known),
  so it is given no rights at all: leaking it reveals card UIDs, nothing more.
  The master keys are generated and held by the site admin and backed up
  off-site (escrow) — losing them means re-keying every card and lock.

### Getting the real UID (fixed or random UID)

Diversification needs the card's **real** 7-byte UID.

- **Fixed UID** (default): the UID seen during anticollision is the real one.
- **Random UID** (optional, for privacy, irreversible on the card): the card
  presents a new random 4-byte ID (first byte `0x08`) on every activation.
  The real UID is only available via `GetCardUID` after an authentication
  with any key — hence key 2:

  ```
  select application SITE_AID
  authenticateAes(key 2, SITE_UID_KEY)     # site-wide, opens nothing
  uid = GetCardUID()                       # real UID, sent encrypted
  authenticateAes(key 1, diversify(SITE_READ_KEY, uid, aid))
  ```

  Costs one extra authentication (tens of ms), only on random-UID cards.
  Only holders of the UID key can link a random-UID card to its real UID.

## Files

All multi-byte integers are **little-endian** (the DESFire wire convention).
Both files are StandardDataFiles with communication mode **full** (encrypted +
MAC'd) and access rights: read = key 1, write = key 0, read&write = key 0,
change access rights = key 0.

### File 0 — header (16 bytes)

| Offset | Bytes | Field | Notes |
|-------:|------:|-------|-------|
| 0 | 1 | `format_version` | layout version; currently `1`. `0` is invalid |
| 1 | 1 | `entry_count` | number of valid entries in file 1 (0…`file 1 size / 4`) |
| 2 | 2 | reserved | must be zero in format 1 |
| 4 | 4 | `credential_id` | unique per card; what is logged / blacklisted |
| 8 | 4 | `valid_until` | **unsigned** Unix time (UTC, s) — valid until 2106-02-07; `0` = no expiry |
| 12 | 4 | `issued_at` | **unsigned** Unix time (UTC, s) when the encoder last wrote this card |

16 bytes = one AES block. `format_version` comes first so a reader can reject
an unknown layout before interpreting anything else. A card with all-zero
header (blank or half-personalised) is rejected because `format_version = 0`.

`issued_at` serves audit and ordering; whether locks may also use it as a
lower bound for their clock ("it is at least this late") is decided with the
time-sync implementation — see `docs/lifecycle-and-security.md` §2.5.

**No year-2038 problem:** `valid_until` and `issued_at` are *unsigned* 32-bit
and run until 2106. Implementations must not pass them through a signed 32-bit
`time_t` (as on some embedded C libraries, e.g. the Arduino ESP32-C3 build) —
keep them as `uint32_t` end to end.

### File 1 — access list (4 bytes per entry)

File size is a multiple of 4, fixed at personalisation (default **128 bytes =
32 entries**, maximum 256 bytes = 64 entries). Only the first `entry_count`
entries are valid; the rest must be zero.

| Offset in entry | Bytes | Field | Notes |
|----------------:|------:|-------|-------|
| 0 | 1 | `type` | `0x01` = door, `0x02` = zone; any other value: entry ignored |
| 1 | 2 | `target_id` | door ID or zone ID, 1…65535 (`0` is invalid) |
| 3 | 1 | `time_profile` | `0` = always; `1…255` = profile defined in the lock |

- **Door entry:** opens exactly the lock with that door ID.
- **Zone entry:** opens every lock that is a member of that zone (e.g.
  "Ward 3", "Maintenance", "All exterior doors"). A new lock added to a zone
  works immediately for all cards carrying the zone — no card update needed.
- **Time profiles** (e.g. "Mon–Fri 07:00–19:00") are defined in the lock and
  delivered by admin card; the card only references them by number. Profile
  definitions and the site time zone: [`time-profiles.md`](time-profiles.md).
  Firmware that does not know a profile treats the entry as **not matching**
  (fail closed).

Address space: 65 535 doors and 65 535 zones. The card size depends only on how
many rights one person has, not on how big the site is.

## Lock-side data (for reference)

Not stored on the card, set during commissioning / by admin card:
`site_aid`, `door_id` (16-bit), the list of `zone_id`s the lock belongs to
(up to 16), time-profile definitions, blacklist.

## Multiple sites on one card

One card can carry the applications of several independent sites — e.g. your
home, the hospital you work at, the EMS station you volunteer for and your
workshop:

```
DESFire card
├── App 4F4331  test site (bench)       own keys
├── App 3A7C19  home                    own keys (you)
├── App 91E2B0  hospital                own keys (hospital IT)
├── App 4D0866  EMS station             own keys (EMS admin)
└── App C61572  workshop                own keys (you)
```

- **Independent:** each site's admins hold only their own issuer and read
  keys. A site cannot read or change another site's application — DESFire
  enforces this per application.
- **Locks see only their site:** a lock is commissioned with its `site_aid`
  and selects only that application.
- **Within one site,** buildings, wards and departments are **zones** in the
  site's single application — not separate applications.
- **Capacity:** DESFire EV1 holds up to 28 applications; one OpenCylinder
  application with the default access list needs a few hundred bytes, so a 4K
  card holds well over ten sites.
- **Other systems** (canteen, time recording, …) can share the card as well.

### The card belongs to its holder (card master key)

The holder of the **card master key** cannot read any site's data, but can
**delete applications or format the whole card**, take the card over by
changing the master key, and change **irreversible** card settings (e.g.
switch on random UID).

OpenCylinder gives that power to **nobody but the cardholder**, and only if
the holder wants it:

- **Card key settings `0x0F` (free create):** every site creates its own
  application without any card-level key. An application, once created, is
  protected by its own key 0: only the site that created it can change or
  delete it (`DeleteApplication` authenticated with that application's key 0).
- **Open card:** factory card master key. Anyone with a reader can format the
  card (a nuisance: the holder needs a new card or a rewrite; no access is
  gained).
- **PIN card (optional, recommended):** the card master key is
  `Argon2id(PIN, "OpenCylinder card PIN v1" ‖ salt)`, 16 bytes, AES. PIN: at
  least 6 digits; default cost t = 3, m = 64 MiB, p = 1. Formatting, changing
  the card key and the card configuration (random UID) need the PIN. No
  organisation keeps a master key, and any OpenCylinder manager can reset the
  card with the PIN.

The salt is stored on the card, in the **OpenCylinder info application**:

| | |
|---|---|
| AID | `4F434F` ("OCO") |
| Keys | 1 AES key = the card master key (so nobody can replace the salt without the PIN) |
| File 0 | 64 bytes (version 1: 32), plain, **free read**, write with key 0 |

File 0 layout (little endian):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | magic `"OC"` |
| 2 | 1 | version = 2 (1: no backup code, 32-byte file) |
| 3 | 1 | mode: 1 = PIN |
| 4 | 1 | KDF: 1 = Argon2id |
| 5 | 1 | time cost t |
| 6 | 1 | log2(memory in KiB) |
| 7 | 1 | parallelism p |
| 8 | 16 | salt (random) |
| 24 | 1 | flags: bit 0 = backup code present |
| 25 | 7 | reserved, 0 |
| 32 | 24 | card key, AES key wrap (RFC 3394) with `Argon2id(code, "OpenCylinder backup code v1" ‖ salt)` (same t, m, p), or 0 |
| 56 | 8 | reserved, 0 |

**Backup code (optional):** 20 characters from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`
(100 bits), printed as `XXXXX-XXXXX-XXXXX-XXXXX` and shown once. It works
wherever the PIN is asked. The wrapped key is public, so only a high-entropy
code may wrap it. The PIN itself is never wrapped, since 6 digits could be
guessed offline. A PIN change issues a new code; the old one stops working.

Protecting a card:
1. Create the info application and file 0.
2. Write file 0.
3. Set its key to the card key.
4. Change the card master key (factory → AES card key, key version 1).
5. Check that the factory key is refused.

Removing the PIN deletes the info application and restores the factory key.
The factory key must be restored as **plain DES zero without a key version**;
2TDEA with a version byte was refused later with an integrity error (91 1E) on
an EV3.

**Junk applications.** Free create lets anyone holding the card to a reader
add applications until the memory is full. That is a nuisance, not a security
problem. The holder resets the card with the PIN, and each site writes its
card again.

### Why not DAM

DESFire EV2/EV3 *Delegated Application Management* would let one **card
issuer** keep the card master key and grant every other site a slot with a
memory quota. That prevents junk applications, but it makes every site depend
on the issuer:
- no grant, no site;
- no issuer, no new sites, ever;
- only the issuer can reset the card;
- the issuer must guard its keys for every card it ever handed out.

OpenCylinder therefore does **not** use DAM. The mechanism is documented below
and implemented in the examples, for anyone who needs it.

### DAM in practice (alternative, not used by the manager; implemented in the examples, verified on a DESFire EV3)

1. **Card owner, once per card:** set the three DAM keys at card level —
   `0x10` auth, `0x11` MAC, `0x12` ENC (2TDEA), authenticated with the card
   master key. A factory-fresh EV3 has **no usable DAM keys**; `formatpicc`
   deletes applications but **keeps** the DAM keys.
2. **Card owner, per site — the grant:** for one AID, DAM slot and quota
   (blocks of 32 bytes) the owner computes
   `part1 = AID(3, LE) | slot(2, LE) | slot version | quota(2, LE) | KS1 | KS2`,
   `EncK = 2TDEA-CBC(DAM ENC key, IV 0, 7 random | initial app key(16) | key version | 0-pad to 32)`,
   `DAMMAC = CMAC(DAM MAC key, 0xC9 | part1 | EncK)` and hands
   `part1, EncK, DAMMAC` plus the DAM auth key to the site. The DAM MAC and
   ENC keys never leave the owner.
3. **Site:** authenticates with the DAM auth key, sends
   `CreateDelegatedApplication` (`0xC9 part1`, then `0xAF EncK | DAMMAC`) and
   immediately replaces the initial app key with its **own** keys (issuer,
   read, UID key as in [Application](#application)). The card verifies the
   DAMMAC: the site can create only that AID, in that slot, within that
   quota. One OpenCylinder application needs 10 blocks (application 5, files
   5); the examples grant 16.
4. **Locks need nothing new:** a lock selects its own site AID and never sees
   how an application was created.

Bench tooling: `examples/hospital/dam_setup.py --grant --out FILE` is the
owner's side (computes the grant with `examples/hospital/dam.py`, verified
against the Proxmark3 implementation); `write_test_card.py --dam SLOT --grant
FILE` is the site's side and passes only the grant and the DAM auth key to the
Proxmark3 (`hf mfdes createdelegateapp --enck --dammac`, a small client patch
in `tools/proxmark3/`). Verified on a DESFire EV3: the site created its
application without ever holding the owner's DAM ENC/MAC keys.

### Privacy

- If the application list is readable without authentication, any reader can
  see which sites a card belongs to. The card owner can require the card
  master key for listing (trade-off: tools must then know which AID to try).
- The fixed 7-byte UID makes a card trackable. DESFire EV1 and later support a
  **random UID**, which this format supports via key 2 (see
  [Getting the real UID](#getting-the-real-uid-fixed-or-random-uid)).
  The holder switches it on with the PIN (`SetConfiguration` option 0,
  bit 1; **irreversible**). Each site finds the real UID via key 2 of its own
  application. A site that is not on the card yet needs the holder's PIN once
  (`GetCardUID` with the card master key) to diversify its keys. The PIN card
  key itself does not depend on the UID, because it uses the salt.

## How a cylinder decides (pseudocode)

```
select application SITE_AID
uid = real UID   (random-UID card: via key 2 + GetCardUID, see above)
if not authenticateAes(key 1, diversify(SITE_READ_KEY, uid, aid)): reject  # wrong/cloned card
read file 0 (16 bytes, full mode)
if format_version != SUPPORTED_FORMAT_VERSION:  reject   # unknown layout: never guess
if entry_count > MAX_ENTRIES:                   reject   # malformed
if valid_until != 0 and time_unknown:           reject   # can't check expiry: fail safe
if valid_until != 0 and now > valid_until:      reject   # expired
if credential_id in local_blacklist:            reject   # revoked
read file 1 (entry_count * 4 bytes, full mode)
for each entry:
    matches_target = (type == DOOR and target_id == THIS_DOOR_ID)
                  or (type == ZONE and target_id in THIS_LOCK_ZONES)
    if matches_target and profile_allows(time_profile, now):
        accept -> engage clutch
reject                                                  # no matching entry
```

`profile_allows(0, now)` is always true. For any other profile it requires a
known time and a known profile definition.

## Versioning rules

- Changing the meaning, size or position of any field → **new
  `format_version`**, and this document gets a section for the new layout.
- Firmware states the format versions it supports (`kCardFormatVersion` in
  `firmware/include/version.h`) and **denies** any other version — for a lock,
  failing closed is the only safe default.
- A migration path (firmware accepting both N and N+1 during a card re-issue)
  must be explicit and documented, never implicit.

## Security notes

- **Why not UID-only:** the card must *prove* it holds the (diversified) site
  read key without ever sending it. A copied UID, or a "magic" card faking the
  UID, cannot pass `authenticateAes`.
- **Key separation:** a lock compromised in the field leaks at most the read
  key — it cannot be used to rewrite genuine cards (that needs the issuer key).
- **Known limit:** with symmetric keys, someone who extracts the master site
  read key *from a lock* could build a forged card. Mitigations: hardware key
  storage in the lock (`docs/lifecycle-and-security.md`), per-card
  diversification. A later format may add an issuer **signature** over the
  record (asymmetric: locks hold only a public key) to close this completely.

## Personalisation

Done at the encoder (desktop reader + management tool), never at the lock:

1. Know the real UID: on a fixed-UID card it is visible; on a random-UID card
   it comes from `GetCardUID` with the holder's PIN (card master key).
2. Nothing at card level: the site uses free create. (If the holder chooses
   a PIN, the card is protected **after** the site application is written;
   see [The card belongs to its holder](#the-card-belongs-to-its-holder-card-master-key).)
3. Check the card's application list for a collision with the site AID,
   then create the site application with **3 AES keys**: key 0 (issuer) and
   key 1 (site read) diversified, key 2 (UID key) site-wide.
4. Create file 0 (16 bytes) and file 1 (default 128 bytes), communication mode
   full, access rights as above (key 2 has no file rights).
5. Write the header (`format_version = 1`, `issued_at = now`) and the access
   list.
6. Verify with the Proxmark3.
7. *Optional, irreversible:* switch on random UID — only after steps 1–6, and
   only if the owner's own application (with a known UID key) is on the card.
   The encoder must require an explicit confirmation.

No NDA, no vendor tool.
