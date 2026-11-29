# libopencylinder

The OpenCylinder lock logic as a **plain C99 library** — for lock
manufacturers who want to read OpenCylinder cards in their own electronics.

- **No dependencies:** no heap, no OS, no stdio, no time_t. Works on any
  32-bit microcontroller; compiles as C and as C++.
- **MIT licence:** use it in commercial products, closed or open, without
  asking.
- **Proven equal to the reference:** it passes every vector of the
  [conformance suite](../conformance/README.md), like the OpenCylinder bench
  firmware and the manager do.

> [!NOTE]
> **Status 0.1 — the card format is still draft (format version 1, not frozen).**
> The API and the format can change before 1.0. Every change to how a card is
> interpreted bumps the card's `format_version`, and the conformance vectors
> change with it. See [`spec/card-format.md`](../spec/card-format.md#versioning-rules).

## What is in it — and what is not yet

| Module | Status | Header |
|---|---|---|
| Access decision on a user card (header checks, door / zone entries, profiles, blacklist, expiry, time-unknown rule) | ✅ 0.1 | [`oc_decision.h`](include/opencylinder/oc_decision.h) |
| Clock: Y2038-safe dates, POSIX TZ rules incl. southern hemisphere, time profiles incl. night shifts, rollback rule | ✅ 0.1 | [`oc_time.h`](include/opencylinder/oc_time.h) |
| Signed maintenance bundles (blacklist, profiles, time) | ⏳ next — today in the [bench firmware](../firmware/lib/management/) (C++) | — |
| Commissioning (ECIES to the lock's device key) | ⏳ next — today in the bench firmware | — |
| DESFire session (AES authentication, secure messaging) | ⏳ next — today in the bench firmware | — |

The crypto-based modules will come with a small **platform interface** (random
numbers, AES, CMAC, SHA-256, ECDSA P-256, key storage), so a vendor plugs in
its own hardware crypto and secure key storage.

## Use

```c
#include "opencylinder/oc_decision.h"

/* What this lock knows after commissioning. */
static const uint16_t zones[] = {3, 4};
static const uint32_t blacklist[] = {2001};
static const oc_time_profile profiles[] = {
    {1, OC_MON | OC_TUE | OC_WED | OC_THU | OC_FRI, {{6 * 60, 20 * 60}, {0, 0}}},   /* Mon-Fri 06-20 */
};
static oc_tz_rule tz;    /* oc_parse_posix_tz("CET-1CEST,M3.5.0,M10.5.0/3", &tz) at start-up */

oc_decision on_card(const uint8_t file0[16], const uint8_t *file1, size_t file1_len,
                    bool time_known, uint32_t now_utc)
{
    /* file0 / file1: read AFTER AES authentication with this site's read key (key 1). */
    const oc_lock_config lock = {4, zones, 2, blacklist, 1, profiles, 1, &tz};
    oc_card_header h;
    if (!oc_parse_header(file0, 16, &h)) return OC_DENY_MALFORMED;
    return oc_decide(&h, file1, file1_len, &lock, time_known, now_utc).decision;
}
```

`oc_check_header()` runs the header checks alone, so a lock can refuse an
expired or blacklisted card before it reads the access list.

## Build and test

```bash
make -C libopencylinder test             # unit tests + 43 conformance vectors
make -C libopencylinder CC=clang test
```

Or just add `src/*.c` and `include/` to your own build — there is nothing to
configure. CI builds it with GCC and Clang, `-Wall -Wextra -Wpedantic
-Wconversion -Werror`, with address and undefined-behaviour sanitizers, and
as C++.

## Your responsibilities as an integrator

The library decides on bytes that **your** firmware read from the card. Before
calling it you must:

1. select the site's application and **authenticate with AES** using the
   card's diversified read key (key 1; NXP AN10922, input UID ‖ AID — see the
   spec). Without authentication a cloned card's bytes would be trusted;
2. read file 0 and the first `entry_count × 4` bytes of file 1 in **full
   (encrypted) communication mode**;
3. keep the lock configuration (door, zones, blacklist, profiles, time zone)
   and the clock's high-water mark in tamper-resistant storage;
4. drive the actuator **only** on `OC_OPEN`, and fail safe otherwise.

Security reports: [`SECURITY.md`](../SECURITY.md). Threat model:
[`docs/threat-model.md`](../docs/threat-model.md).
