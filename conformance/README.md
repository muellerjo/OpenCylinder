# Conformance vectors

Language-neutral test cases that every implementation of the OpenCylinder lock
decision must pass — the reference in Python, the C library, the bench
firmware, and **your** implementation.

| File | What |
|---|---|
| [`decisions-v1.json`](decisions-v1.json) | 43 vectors for card format version 1: card bytes, lock configuration, time, expected decision |
| [`decisions-v1.h`](decisions-v1.h) | the same vectors as a C header (generated) |
| [`generate.py`](generate.py) | generates both from the reference implementation |

Each vector names a lock (from `locks`), the card's file 0 and file 1 (hex),
whether the lock knows the time, the time (Unix UTC seconds) and the expected
decision — one of `open`, `unknown_format`, `malformed`, `time_unknown`,
`expired`, `blacklisted`, `not_at_this_time`, `no_right`. For `open` the
matching entry (`[type, target]`) must match too.

Locks carry their time zone both as a POSIX TZ rule (`tz_posix`, what a lock
stores) and as an IANA name (`tz_iana`, what the reference computed with).
The cases include night shifts, daylight-saving changes in both hemispheres,
dates after 2038, the largest values, and malformed cards.

## Who passes today

| Implementation | Result | Run |
|---|---|---|
| Reference (manager, Python) | generates them | `python3 conformance/generate.py --check` |
| [`libopencylinder`](../libopencylinder/) (C99) | ✅ 43 / 43 | `make -C libopencylinder test` |
| Bench firmware (`firmware/lib/access_decision`, C++) | ✅ 43 / 43 | `firmware/test/host/run_all.sh` |

## Changing the vectors

Change the reference or the case list in `generate.py`, run it, and commit the
regenerated files with the change. CI fails when the committed files differ
from what the reference produces. A vector never changes meaning silently: a
different expected result for the same card bytes means a new card
`format_version` (see the spec's versioning rules).
