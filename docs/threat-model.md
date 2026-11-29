# Threat model

*Status: 2026-11-29. Living document — every change to the card format, the
lock or the manager should check it. Complements
[`lifecycle-and-security.md`](lifecycle-and-security.md) (processes) and
[`commissioning.md`](commissioning.md) (bootstrap).*

Legend: ✅ mitigated and tested · ⚠️ partly mitigated / by design · ❌ open.

## What we protect

| Asset | Where it lives | Why it matters |
|---|---|---|
| The door | the lock | the whole point |
| Site keys: issuer (write), read, UID, admin issuer, admin read; management signing key | manager vault (sealed with the KEK); read / UID keys and the public management key in each lock | issuer key = forge cards; read key = clone-proofing; signing key = forge maintenance cards |
| Lock device key pair | the lock | commissioning is encrypted to it |
| Lock state: door, zones, blacklist, profiles, clock high-water mark | the lock | changing it changes who gets in |
| Card master key (holder's PIN / backup code) | derived on demand; the PIN is stored nowhere | erasing or taking over a holder's card |
| Personal data (names, rights, history) | the manager only — cards carry credential numbers, not names | privacy |
| Manager KEK (`master.key`) | manager data folder, or `OCM_MASTER_KEY` | opens all site keys in a database copy |

## Who might attack

| | Attacker | Capability |
|---|---|---|
| A1 | Stranger with a reader (Proxmark, phone) | talks to cards in range, a few cm |
| A2 | Holder of a valid card | wants more rights, or to keep using a revoked card |
| A3 | Someone at the door | physical access to the outer knob, tools, time |
| A4 | Someone with a lock in hand | stolen or second-hand cylinder, lab equipment |
| A5 | Another organisation sharing the card | its own application on the same card |
| A6 | Attacker against the manager | network access, a stolen database copy, a malicious or careless operator |
| A7 | Supply chain | compromised dependency, tool or build |
| A8 | Finder of a lost admin card | a maintenance or lock card |

## Threats and mitigations

### Cards

| Threat | Mitigation | Status |
|---|---|---|
| A1 clones a card by its UID | AES mutual authentication with a per-card diversified key (AN10922); the UID alone opens nothing | ✅ bench + real EV1/EV3 |
| A1 sniffs and replays a session | DESFire AES session with random challenges; encrypted reads | ✅ |
| A1 **relays** a card (extends its range to a lock while the holder is elsewhere) | DESFire EV2/EV3 *proximity check* exists but is **not used** yet | ❌ open — mitigation: use the proximity check on EV2/EV3 |
| A2 rewrites own card for more rights | write needs the issuer key (key 0), which no lock holds | ✅ |
| A2 keeps using a revoked card | blacklist via maintenance cards; card validity periods | ⚠️ inherent to offline: a lock learns of a revocation only from the next maintenance card — keep validity periods short |
| A1 erases a holder's card | PIN card: erase needs the PIN; open card: anyone can | ⚠️ by design, the holder's choice |
| A1 fills a shared card with junk (free create) | holder resets with PIN; nobody gains access | ⚠️ accepted ([why no DAM](../README.md#why-opencylinder-does-not-use-dam)) |
| A1 guesses a holder's PIN | Argon2id (64 MiB) per guess + a card authentication per guess, online at the card; or offline from a **recorded** reset session | ⚠️ 6 digits: days per card, and the reward is erasing the card, not access. Longer PINs or the backup code are stronger |
| A1 guesses the backup code | 100 bits | ✅ |
| A1 tracks a person by the card UID | optional random UID (irreversible, needs the PIN) | ✅ verified on EV3 + lock |
| A5 reads or changes our application | separate application, own keys; deletion only with that application's key | ✅ verified on EV3 |

### Lock

| Threat | Mitigation | Status |
|---|---|---|
| A8/A6 forges a maintenance card | ECDSA P-256 signature of the site; the lock holds only the public key | ✅ |
| Old maintenance card replayed to undo a newer blacklist | monotonic sequence number per site | ✅ |
| Old admin card turns the clock back to revive expired cards | rollback rule (≤ 5 min behind the high-water mark); stale bundles may only move the clock forward | ✅ |
| Clock lost (battery change) | cards with an expiry or time profile are refused until the time is set | ✅ fail closed |
| A3/A4 takes over a blank lock | commissioning is encrypted to this lock's device key; a blank lock opens nothing | ✅ |
| A4 re-commissions a stolen lock | an owned lock ignores commissioning; hard reset needs the cylinder removed and wipes all site keys | ✅ |
| A4 extracts keys from the microcontroller | bench lock: keys in **plain flash** | ❌ open — production: hardware key storage (nRF54L15), tamper response |
| A4 side-channel / fault injection | — | ❌ not yet assessed (production hardware) |
| A3 forces the outer knob | the clutch decouples the knob; strength not yet built or tested | ❌ open — mechanics, test rig H3 |
| A3 drills / pulls / snaps the cylinder | — | ❌ open — mechanics; a certified body is the realistic path ([§5](lifecycle-and-security.md)) |
| Dead battery / hung MCU locks people out | inside knob always coupled (free egress); emergency power from outside planned | ⚠️ mechanical override still open |
| Remote attack | no radio in offline builds — nothing to attack remotely | ✅ by design |
| Malicious firmware flashed | bench: USB flashing; production: secure boot | ❌ open — production |

### Manager and tools

| Threat | Mitigation | Status |
|---|---|---|
| A6 web attacks (CSRF, XSS, clickjacking) | CSRF tokens, strict CSP without inline code, `X-Frame-Options: DENY`, `SameSite=Strict` cookies | ✅ tested |
| A6 password guessing | Argon2id, ≥ 10 characters, throttling per user and IP, audit | ✅ |
| A6 steals a database copy or backup | site keys sealed (AES-256-GCM) with the KEK, which is not in the database; backups keep key and database apart | ✅ |
| A6 gets the database **and** the KEK | all site keys exposed → re-key the site | ⚠️ the KEK is a file next to the database — production: HSM / TPM / OS keyring |
| A6 careless or malicious operator | roles (owner, admin, operator, auditor), every action in the audit log; key download needs the password | ⚠️ an owner can do a lot — that is the job |
| A6 steals an encoder-agent token | it runs only reader commands, but it **receives** the reader commands, which include per-card diversified keys of the cards being written | ⚠️ revoke tokens, short validity, HTTPS only |
| A6 runs a malicious manager server | it can command the agent's Proxmark3 to write or erase the card on the reader | ⚠️ only connect an agent to a server you trust |
| A7 compromised dependency | few dependencies, pinned versions, an SBOM per release ([`sbom.md`](sbom.md)) | ⚠️ no signed releases yet |
| A8 finds a lost admin card | maintenance cards expire after ≤ 30 days, carry no keys, only signed data; lock cards target one lock | ✅ |

## Privacy

- Cards carry **credential numbers**, not names. Names and rights stay in the
  manager.
- The lock keeps a local event log; it cannot be read out yet. Before it can,
  rules for who may see it and how long it is kept are needed.
- Random UID stops tracking by the card's serial number.

## Biggest open items, in order

1. Keys in hardware key storage, secure boot (production MCU).
2. Mechanics: clutch strength, cylinder body, mechanical override.
3. Relay attacks: DESFire proximity check on EV2/EV3 cards.
4. KEK in an HSM / TPM / OS keyring for server installations.
5. Signed releases.
