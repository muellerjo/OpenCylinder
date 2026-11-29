# Prior art: BlueID — the security stack inside commercial locks (incl. Uhlmann & Zacher)

*Compiled 2026-11-29 from BlueID's public website and documentation
(docs.blueid.net) and the U&Z cylinder manual linked there. Facts in our own
words with short quotes; nothing copied wholesale. "Inference" marks our
conclusions. Companion to the mechanical notes in
[`hardware/mechanics/prior-art/uhlmann-zacher-clex.md`](../hardware/mechanics/prior-art/uhlmann-zacher-clex.md).*

## In one paragraph

BlueID GmbH (founded 2006, Munich area) sells **access-as-a-service**: a
cloud ("Trusted Service", with a "Trust Center" PKI) that issues **signed
tokens** to smartphones and NFC cards, plus a **C SDK** that lock makers build
into their firmware. Locks verify tokens **offline**. Hardware comes from
partners: **"Uhlmann & Zacher secured by BlueID"**, "Iseo secured by BlueID",
"Südmetall secured by BlueID". A standard U&Z knob cylinder (CX2122) becomes a
BlueID lock by commissioning, not by hardware changes. Business model: hardware
(the knob cylinder "from 400 EUR") plus monthly fees for the cloud.

## Architecture

| Part | What it does |
|---|---|
| Trusted Service (cloud) | ID ("Identity as a Service") + ACCESS ("Access as a Service"): users, groups, permissions; creates **tokens** and signs them |
| Trust Center | PKI used when locks ("secured objects") and phones/cards are initialised |
| Token | the key for **one command** (e.g. open) between **one device and one lock**, with a time window and a channel; "digitally signed by the BlueID Trusted Service". Not stored in the lock — so no per-lock limit; a phone can hold > 64,000, an NFC "token card" ≈ 500 |
| Lock (secured object) | verifies the token signature offline; keeps revocations and a user-access log; BLE and NFC (smartphone NFC "onTouch" since 2022) |
| Apps / APIs | Keys App, Lock Admin App (commissioning, maintenance, firmware update), Token Writer App; REST/Operator API with OAuth2 client credentials (scopes such as `tokens:create`, `tokens:delete` = revoke, `sync`); mobile SDKs |

**Revocation:** revoked tokens are listed in the lock (U&Z: up to **300**
entries, "overwritten once they expire"; nRF52840 reference: 310). Since 2022
revocations can also be removed again (tokens on rewritten NFC cards).

## Lock initialisation — who holds the keys

- A Java tool (`sdkforc-initializer`) runs at the lock maker's production line,
  online to BlueID's Trust Center. It **"generates a new set of cryptographic
  keys for each secured object and sends it to the BlueID Trust Center"**,
  which returns the lock's ID.
- Output: a binary image (BCF) flashed into the lock, or JSON that "contains
  private keys and client secrets". Keys are **ECC secp256r1** (P-256): the
  lock's private key (32 bytes) and the operator's public key (64 bytes).
- → **Inference:** the lock's private key is generated **outside** the lock,
  on the production PC, and the vendor's Trust Center knows the lock's
  identity. The lock trusts whatever the BlueID cloud signs.

## The reference firmware ("Ready2Go") on Nordic nRF52

- Prebuilt firmware with the SDK for C, for **nRF52832** (64 KB RAM, 512 KB
  flash) and **nRF52840** (256 KB RAM, 1 MB flash); other platforms on request.
- Components: crypto provider (micro-ecc / Arm CryptoCell-310 on nRF52840 —
  the pages name both), TRNG, BLE service, RTC time provider, record store for
  revocations and the incident log (flash), key and certificate store.
- **Firmware signing:** the bootloader checks the application's signature
  **on every boot** — SHA-256 + ECDSA P-256. The DFU key pair ships in the
  project and "should be changed by customer".
- Power presets: BLE advertising every 500 ms **< 30 µA**, every 50 ms < 323 µA;
  a command costs 0.83–1.2 mA while it runs.
- Uninitialised lock or corrupt init data → the nRF52 goes into **System-Off**;
  a service key must be presented to start programming (U&Z release v4).
- Open-source parts listed: micro-ecc, SHA-2, mbedTLS, TinyCBOR, nanopb
  (firmware); Bouncy Castle, Protobuf (initializer).
- SDK for C 4.0 (2020) **removed DESFire support** — BlueID's own NFC "token
  cards" carry PKI tokens instead.

## What the U&Z integration reveals

- **Two processors in the U&Z knob:** release notes mention an "AVR library",
  "AVR FW update" and a command comparing "AVR firmware" — the U&Z module
  keeps its own 8-bit **AVR** for the mechanics, the **nRF52** runs BlueID.
  (Inference: a separate mechanics controller, the way our design plan's D3
  "encapsulated actuator with its own tiny MCU" would do it.)
- **Commissioning:** stock U&Z cylinder "in original packaging" → teach in the
  **U&Z service-key card** (wake the unit, three long beeps, then present the
  card within 15 s) → set the clock in the app → create the lock in the cloud →
  assign it with the app. Known issue in the "Clex private" variant: "if no
  service key is learned, the BlueID Token Card is recognized as service key"
  — **trust on first use**: the first card presented becomes the admin.
- **Motor positions as app commands:** remove battery cap (`ubdc`), remove lock
  (`urmv`) — the same three motor functions as in our plan (§3.6: couple,
  battery cover, knob release). Battery change for cylinders: app →
  "Change battery" retracts the cover's locking pins.
- **Clock:** "initial time is 01/01/2016", drift "about 10 minutes per year",
  set "once a year". Commands `time`/`gtim`.
- **Logs:** user-access log **275 entries** (FIFO).
- **Other details:** office mode (permanent engagement, stored persistently
  since 2020); firmware update refused at critically low battery; low battery
  signalled by the buzzer on every opening; a "lock not horizontal → flashes
  red" check (U&Z-specific troubleshooting); battery: 2 × CR2 in the
  cylinder (U&Z manual), CR123A in the door handle.
- **Cards:** the U&Z cylinder reads MIFARE Classic and DESFire (U&Z manual);
  the BlueID docs don't say what is stored on cards beyond "tokens".

## Comparison with OpenCylinder

| | BlueID (+ U&Z) | OpenCylinder |
|---|---|---|
| Who issues access | the vendor's cloud signs every token | your own manager, offline |
| Lock's private key | generated on the production PC, registered at the vendor's Trust Center | the lock generates its own device key pair; commissioning is encrypted to it |
| First admin | trust on first use (first card in 15 s becomes service key) | commissioning card encrypted to this one lock, verified with its QR / identify card |
| Signature scheme | ECDSA P-256 tokens; signed firmware | ECDSA P-256 maintenance bundles; firmware signing still open (threat model) |
| Data on the card | per-lock tokens (≈ 500 on a card) | rights per site (doors, zones, profiles) — one entry opens a whole zone |
| Radio | BLE always advertising (< 30 µA) | none — nothing to attack remotely, no standby cost |
| Several organisations on one card | not described | the core feature |
| Openness | closed; APIs documented | everything open |
| Product status | certified (EN 15684, VdS, fire doors) | early development |

## Takeaways for OpenCylinder

1. **Signed firmware, checked on every boot** (SHA-256 + ECDSA P-256) is the
   industry baseline — and the pitfall of a shipped default DFU key shows why
   the key must be the owner's. → threat model, open item "signed releases /
   secure boot".
2. **Uninitialised = System-Off** until a service card appears: a good default
   for our FACTORY state (no radio, no reader polling beyond the wake-up).
3. **Refuse firmware updates on a weak battery.**
4. **Revocation storage of ~300 entries** is what a commercial cylinder ships
   with; our blacklist sizing (spec) is in the same range.
5. **Trust on first use is a real weakness** (their own known issue shows the
   wrong card becoming admin). Our encrypted-to-the-device commissioning avoids
   it — worth stating in the README comparison.
6. **Separate mechanics MCU** (U&Z AVR + BlueID nRF52) supports our D3 idea of
   an encapsulated actuator with its own controller.
7. **Clock:** a cylinder RTC drifts ~10 min/year; plan for a yearly time update
   (our maintenance card) and keep the rollback rule.

## Sources

- BlueID website: <https://www.blue-id.com/de>, knob cylinder product page
  <https://www.blue-id.com/de/produkte/knaufzylinder>, OEM page, integrations,
  about us.
- BlueID docs, U&Z section: <https://docs.blueid.net/en/BlueID-Locks/UUZ/> —
  installation manuals (cylinders, door handles, wall readers), Signaling,
  Troubleshooting, release notes v3–v14.
- BlueID developer docs: system overview, "Initialization of Locks", Ready2Go
  (nRF52 family, nRF52840), SDK for C release notes 3.3–4.0.2, App Security,
  Synchronization, OAuth2, open-source components.
- U&Z "Clex private elektronisches Knaufmodul CX2122/24/26, Bedienungs- und
  Montageanleitung", doc. 0796 v1.03 (2018), linked from the BlueID docs — the
  manual forbids reproduction; only facts are used here.
