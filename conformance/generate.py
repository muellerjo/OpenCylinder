#!/usr/bin/env python3
"""Generate the OpenCylinder lock-decision conformance vectors.

    python3 conformance/generate.py          # writes decisions-v1.json and decisions-v1.h
    python3 conformance/generate.py --check  # fails if the committed files are out of date

The expected results come from the reference implementation
(manager/src/ocmanager/protocol/decision.py — spec/card-format.md, "How a
cylinder decides"). Every implementation of the lock decision — the C library
libopencylinder, the bench firmware, a vendor's own code — must reproduce every
vector exactly. Times are chosen in the site's local time (IANA zone) and
stored as Unix UTC seconds; the lock side gets the equivalent POSIX TZ rule.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "manager" / "src"))

from ocmanager.protocol import decision as D  # noqa: E402
from ocmanager.protocol.card import DAY_BITS  # noqa: E402

FORMAT = "opencylinder-decision-vectors/1"

# ------------------------------------------------------------------ locks

LOCKS = [
    {   # 0: a hospital ward door with time profiles, Central European time
        "door": 4, "zones": [3, 4], "blacklist": [2001, 7],
        "tz_iana": "Europe/Berlin", "tz_posix": "CET-1CEST,M3.5.0,M10.5.0/3",
        "profiles": [
            {"id": 1, "days": ["Mon", "Tue", "Wed", "Thu", "Fri"], "intervals": [("06:00", "20:00")]},
            {"id": 2, "days": ["Mon"], "intervals": [("22:00", "06:00")]},                 # night shift
            {"id": 3, "days": ["Sat", "Sun"], "intervals": [("08:00", "12:00"), ("14:00", "18:00")]},
        ],
    },
    {   # 1: a plain door, UTC, no zones, no profiles
        "door": 9, "zones": [], "blacklist": [],
        "tz_iana": "UTC", "tz_posix": "UTC0", "profiles": [],
    },
    {   # 2: southern hemisphere DST (rule start in October, end in April)
        "door": 1, "zones": [100], "blacklist": [],
        "tz_iana": "Australia/Sydney", "tz_posix": "AEST-10AEDT,M10.1.0,M4.1.0/3",
        "profiles": [{"id": 1, "days": ["Mon", "Tue", "Wed", "Thu", "Fri"], "intervals": [("08:00", "17:00")]}],
    },
]


def model(lock: dict) -> D.LockModel:
    profiles = {p["id"]: {"days": p["days"], "intervals": [{"from": f, "to": t} for f, t in p["intervals"]]}
                for p in lock["profiles"]}
    return D.LockModel(lock["door"], set(lock["zones"]), lock["tz_iana"], profiles, set(lock["blacklist"]))


def _min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def lock_json(lock: dict) -> dict:
    """The lock as a lock sees it: numbers only (days mask bit 0 = Monday, minutes of day)."""
    return {"door": lock["door"], "zones": lock["zones"], "blacklist": lock["blacklist"],
            "tz_posix": lock["tz_posix"], "tz_iana": lock["tz_iana"],
            "profiles": [{"id": p["id"], "days": sum(1 << DAY_BITS[d] for d in p["days"]),
                          "intervals": [[_min(f), _min(t) if t != "24:00" else 1440] for f, t in p["intervals"]]}
                         for p in lock["profiles"]]}


# ------------------------------------------------------------------ cards and times

def header(cred=1001, count=None, valid_until=0, version=1, issued=1_790_000_000, entries=()):
    n = len(entries) if count is None else count
    return struct.pack("<BBHIII", version, n, 0, cred, valid_until, issued)


def access(*entries):
    return b"".join(struct.pack("<BHB", t, target, prof) for t, target, prof in entries)


DOOR, ZONE = 0x01, 0x02


def at(lock: int, iso: str) -> int:
    """Local wall time at the lock's site -> Unix UTC seconds."""
    return int(datetime.fromisoformat(iso).replace(tzinfo=ZoneInfo(LOCKS[lock]["tz_iana"])).timestamp())


def utc(iso: str) -> int:
    return int(datetime.fromisoformat(iso + "+00:00").timestamp())


TUE_10 = "2026-11-24T10:00"          # a Tuesday


def cases():
    e_door4 = [(DOOR, 4, 0)]
    yield "open: door entry, always", 0, e_door4, {}, at(0, TUE_10)
    yield "open: zone entry, always", 0, [(ZONE, 3, 0)], {}, at(0, TUE_10)
    yield "no right: other door and zone", 0, [(DOOR, 5, 0), (ZONE, 7, 0)], {}, at(0, TUE_10)
    yield "unknown entry type is ignored (type 0x03 naming zone 3)", 0, [(0x03, 3, 0)], {}, at(0, TUE_10)
    yield "door ID is not a zone ID (door 3 entry, lock in zone 3)", 0, [(DOOR, 3, 0)], {}, at(0, TUE_10)
    yield "unknown format version 2", 0, e_door4, {"version": 2}, at(0, TUE_10)
    yield "malformed: entry_count 65 > 64", 0, e_door4, {"count": 65}, at(0, TUE_10)
    yield "64 entries is allowed, match in the last one", 0, [(DOOR, 100 + i, 0) for i in range(63)] + [(DOOR, 4, 0)], \
        {}, at(0, TUE_10)
    yield "malformed: entry_count 2, access list has only 1 entry", 0, e_door4, {"count": 2}, at(0, TUE_10)
    yield "expired one second ago", 0, e_door4, {"valid_until": at(0, TUE_10) - 1}, at(0, TUE_10)
    yield "valid until exactly now: still valid", 0, e_door4, {"valid_until": at(0, TUE_10)}, at(0, TUE_10)
    yield "time unknown + card with expiry: refused", 0, e_door4, {"valid_until": at(0, TUE_10)}, None
    yield "time unknown + no expiry + profile 0: open", 0, e_door4, {}, None
    yield "time unknown + profile 1: refused (fail closed)", 0, [(DOOR, 4, 1)], {}, None
    yield "blacklisted credential", 0, e_door4, {"cred": 2001}, at(0, TUE_10)
    yield "expired and blacklisted: expired (expiry is checked first)", 0, e_door4, \
        {"cred": 2001, "valid_until": at(0, TUE_10) - 1}, at(0, TUE_10)
    yield "profile 1 (Mon-Fri 06-20) Tue 10:00", 0, [(DOOR, 4, 1)], {}, at(0, TUE_10)
    yield "profile 1 Tue 05:59", 0, [(DOOR, 4, 1)], {}, at(0, "2026-11-24T05:59")
    yield "profile 1 Tue 06:00 (from is inclusive)", 0, [(DOOR, 4, 1)], {}, at(0, "2026-11-24T06:00")
    yield "profile 1 Tue 20:00 (to is exclusive)", 0, [(DOOR, 4, 1)], {}, at(0, "2026-11-24T20:00")
    yield "profile 1 Sat 10:00", 0, [(DOOR, 4, 1)], {}, at(0, "2026-11-28T10:00")
    yield "night profile 2 (Mon 22-06) Mon 23:00", 0, [(ZONE, 4, 2)], {}, at(0, "2026-11-23T23:00")
    yield "night profile 2 Tue 03:00 (belongs to Monday)", 0, [(ZONE, 4, 2)], {}, at(0, "2026-11-24T03:00")
    yield "night profile 2 Tue 06:00 (ended)", 0, [(ZONE, 4, 2)], {}, at(0, "2026-11-24T06:00")
    yield "night profile 2 Mon 03:00 (Sunday night not included)", 0, [(ZONE, 4, 2)], {}, at(0, "2026-11-23T03:00")
    yield "night profile 2 Tue 23:00", 0, [(ZONE, 4, 2)], {}, at(0, "2026-11-24T23:00")
    yield "profile 3 second interval Sat 15:00", 0, [(DOOR, 4, 3)], {}, at(0, "2026-11-28T15:00")
    yield "profile 3 between intervals Sat 13:00", 0, [(DOOR, 4, 3)], {}, at(0, "2026-11-28T13:00")
    yield "unknown profile 9: refused (fail closed)", 0, [(DOOR, 4, 9)], {}, at(0, TUE_10)
    yield "first matching entry blocked by profile, second opens", 0, [(DOOR, 4, 3), (ZONE, 3, 1)], {}, at(0, TUE_10)
    yield "DST: Mon 2026-03-30 04:30 UTC = 06:30 CEST, profile 1 open", 0, [(DOOR, 4, 1)], {}, utc("2026-03-30T04:30")
    yield "DST: Mon 2026-03-30 03:59 UTC = 05:59 CEST, profile 1 closed", 0, [(DOOR, 4, 1)], {}, utc("2026-03-30T03:59")
    yield "DST end: Mon 2026-10-26 05:00 UTC = 06:00 CET, profile 1 open", 0, [(DOOR, 4, 1)], {}, utc("2026-10-26T05:00")
    yield "DST end: Mon 2026-10-26 04:59 UTC = 05:59 CET, profile 1 closed", 0, [(DOOR, 4, 1)], {}, utc("2026-10-26T04:59")
    yield "UTC lock: door entry", 1, [(DOOR, 9, 0)], {}, utc("2026-11-24T10:00")
    yield "UTC lock without zones: zone entry", 1, [(ZONE, 9, 0)], {}, utc("2026-11-24T10:00")
    yield "UTC lock without profile definitions: profile 1 refused", 1, [(DOOR, 9, 1)], {}, utc("2026-11-24T10:00")
    yield "largest credential and expiry values", 1, [(DOOR, 9, 0)], {"cred": 0xFFFFFFFF, "valid_until": 0xFFFFFFFF}, \
        utc("2026-11-24T10:00")
    yield "after 2038: expiry 2042, now 2039", 1, [(DOOR, 9, 0)], {"valid_until": utc("2042-01-01T00:00")}, \
        utc("2039-06-01T12:00")
    yield "after 2038: expired 2040, now 2041", 1, [(DOOR, 9, 0)], {"valid_until": utc("2040-01-01T00:00")}, \
        utc("2041-06-01T12:00")
    yield "southern DST: Sydney Mon 2026-11-23 08:00 AEDT, profile open", 2, [(ZONE, 100, 1)], {}, \
        at(2, "2026-11-23T08:00")
    yield "southern DST: Sydney Mon 2026-11-23 07:59 AEDT, profile closed", 2, [(ZONE, 100, 1)], {}, \
        at(2, "2026-11-23T07:59")
    yield "southern winter: Sydney Mon 2026-06-22 16:59 AEST, profile open", 2, [(ZONE, 100, 1)], {}, \
        at(2, "2026-06-22T16:59")


def expected(lock: int, file0: bytes, file1: bytes, now: int | None) -> tuple[str, list | None]:
    m = model(LOCKS[lock])
    result, reason = m.decide(file0, file1, now)
    if result == D.OPEN:
        kind, target = reason.split(",")[0].split()
        return "open", [DOOR if kind == "door" else ZONE, int(target)]
    if result == D.NO_RIGHT:
        if "format_version" in reason:
            return "unknown_format", None
        if "malformed" in reason:
            return "malformed", None
        return "no_right", None
    return {D.NO_TIME: "time_unknown", D.EXPIRED: "expired", D.BLACKLISTED: "blacklisted",
            D.PROFILE: "not_at_this_time"}[result], None


def build() -> dict:
    vectors = []
    for name, lock, entries, hdr, now in cases():
        f0 = header(entries=entries, **hdr)
        f1 = access(*entries)
        exp, match = expected(lock, f0, f1, now)
        v = {"name": name, "lock": lock, "file0": f0.hex().upper(), "file1": f1.hex().upper(),
             "time_known": now is not None, "now": now or 0, "expected": exp}
        if match:
            v["match"] = match
        vectors.append(v)
    return {"format": FORMAT, "spec": "spec/card-format.md (format version 1), spec/time-profiles.md",
            "decisions": ["open", "unknown_format", "malformed", "time_unknown", "expired", "blacklisted",
                          "not_at_this_time", "no_right"],
            "locks": [lock_json(lk) for lk in LOCKS], "vectors": vectors}


# ------------------------------------------------------------------ C header

def c_header(doc: dict) -> str:
    out = ["/* GENERATED by conformance/generate.py — do not edit. */",
           "/* OpenCylinder lock-decision conformance vectors (" + FORMAT + "). */",
           "#ifndef OC_CONFORMANCE_DECISIONS_V1_H", "#define OC_CONFORMANCE_DECISIONS_V1_H",
           "#include <stdint.h>", "#include <stddef.h>", "",
           "typedef struct { uint8_t id, days; uint16_t from1, to1, from2, to2; } ocv_profile;",
           "typedef struct { uint16_t door; const uint16_t *zones; size_t zone_count;",
           "                 const uint32_t *blacklist; size_t blacklist_count;",
           "                 const ocv_profile *profiles; size_t profile_count; const char *tz_posix; } ocv_lock;",
           "typedef struct { const char *name; int lock; const char *file0_hex; const char *file1_hex;",
           "                 int time_known; uint32_t now; const char *expected;",
           "                 uint8_t match_type; uint16_t match_target; } ocv_vector;", ""]
    for i, lk in enumerate(doc["locks"]):
        z = ", ".join(map(str, lk["zones"])) or "0"
        b = ", ".join(f"{x}u" for x in lk["blacklist"]) or "0"
        ps = []
        for p in lk["profiles"]:
            iv = p["intervals"] + [[0, 0]] * (2 - len(p["intervals"]))
            ps.append(f"{{{p['id']}, {p['days']}, {iv[0][0]}, {iv[0][1]}, {iv[1][0]}, {iv[1][1]}}}")
        out += [f"static const uint16_t ocv_zones_{i}[] = {{{z}}};",
                f"static const uint32_t ocv_blacklist_{i}[] = {{{b}}};",
                f"static const ocv_profile ocv_profiles_{i}[] = {{{', '.join(ps) or '{0, 0, 0, 0, 0, 0}'}}};"]
    out.append("static const ocv_lock ocv_locks[] = {")
    for i, lk in enumerate(doc["locks"]):
        out.append(f"  {{{lk['door']}, ocv_zones_{i}, {len(lk['zones'])}, ocv_blacklist_{i}, {len(lk['blacklist'])}, "
                   f"ocv_profiles_{i}, {len(lk['profiles'])}, \"{lk['tz_posix']}\"}},")
    out += ["};", "", "static const ocv_vector ocv_vectors[] = {"]
    for v in doc["vectors"]:
        mt, mtg = v.get("match", [0, 0])
        out.append(f"  {{\"{v['name']}\", {v['lock']}, \"{v['file0']}\", \"{v['file1']}\", {int(v['time_known'])}, "
                   f"{v['now']}u, \"{v['expected']}\", {mt}, {mtg}}},")
    out += ["};", "#define OCV_VECTOR_COUNT (sizeof ocv_vectors / sizeof ocv_vectors[0])", "",
            "#endif", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    doc = build()
    files = {HERE / "decisions-v1.json": json.dumps(doc, indent=1) + "\n", HERE / "decisions-v1.h": c_header(doc)}
    if a.check:
        stale = [p.name for p, t in files.items() if not p.exists() or p.read_text() != t]
        if stale:
            sys.exit(f"out of date: {', '.join(stale)} — run python3 conformance/generate.py")
        print(f"{len(doc['vectors'])} vectors, up to date")
        return
    for p, t in files.items():
        p.write_text(t)
    counts = {}
    for v in doc["vectors"]:
        counts[v["expected"]] = counts.get(v["expected"], 0) + 1
    print(f"{len(doc['vectors'])} vectors: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
