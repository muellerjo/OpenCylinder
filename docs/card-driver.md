# Card drivers — connect your encoder to the OpenCylinder manager

The manager writes and reads cards through a **card driver**. The Proxmark3 is
the reference driver; a manufacturer's programming device, desktop encoder or
production line can be a driver too. A driver implements **one method** and
the operations its hardware supports — no Proxmark dialect, no text parsing.

*Status: 0.1 — the interface can still change before the manager's 1.0;
changes are announced in the CHANGELOG.*

## The interface

```python
from ocmanager.modules.reader.driver import Op, OpResult

class AcmeEncoder:
    name = "acme-encoder"                    # shown in the card station

    def run(self, ops: list[Op]) -> list[OpResult]:
        """All ops in ONE card session, in order, one result each.
        A failed op must not stop the next ones (some are expected to fail)."""
```

`Op` has a `name`, an `aid` (6 hex digits, big-endian as in the spec, or
`None` for card level), an `auth` (or `None` = no authentication) and `args`.

`Auth(key_no, algo, key, kdf=None, kdf_input=b"")` — `algo` is `aes`, `des`,
`2tdea` or `3tdea`. With `kdf="AN10922"` the key must first be diversified
with `kdf_input` (NXP AN10922).

`OpResult(ok, data=b"", info={}, error="")`.

## The operations

| Operation | `args` | Result |
|---|---|---|
| `card_info` | — | `info`: `uid` (bytes, 7 or 4 for a random ID), `atqa`, `sak`, `ats`, `type` |
| `chip_info` *(optional)* | — | `info`: `free_memory` (int), `key_type`, `rights` (list of (text, "YES"/"NO"), e.g. `("CMK required for create/delete", "NO")`), `product`, `hw_version`, `sw_version`, `storage`, `production`, `batch`, `signature`, `capabilities` |
| `list_apps` | — | `info`: `aids` (list of 6-hex strings) |
| `authenticate` | — | ok / not ok |
| `create_app` | `ks1` (int), `num_keys`, `key_algo` | `auth` `None` = free create |
| `delete_app` | `app_auth` (bool) | `app_auth`: `auth` is the application's key 0 |
| `change_key` | `key_no`, `old_algo`, `old_key`, `new_algo`, `new_key`, `new_version` | |
| `create_file` | `fid`, `size`, `comm` (`plain`/`mac`/`encrypt`), `read`, `write`, `read_write`, `change` (`free`, `key0`…`key13`, `deny`) | standard data file |
| `write` | `fid`, `comm`, `data` | offset 0; `auth` `None` = free write |
| `read` | `fid`, `comm`, `length` (`None` = whole file) | `data` |
| `list_files` *(optional)* | — | `info`: `files` (list of dicts `fid`, `type`, `mode`, `rights`, `settings`) |
| `format` | — | erase the card (card master key in `auth`) |
| `get_uid` | — | `data`: the real 7-byte UID (also of random-UID cards) |
| `set_config` | `param` (int), `data` | DESFire SetConfiguration (random UID: param 0, data `02`) |

The exact list with descriptions is `OPS` in
[`driver.py`](../manager/src/ocmanager/modules/reader/driver.py). Return
`OpResult(False, error="…")` for anything your hardware cannot do; the card
station then shows the step as failed. A driver that supports only
`card_info`, `list_apps` and `read` already gives a read-only card station.

## Install and select it

```toml
# your package's pyproject.toml
[project.entry-points."ocmanager.card_drivers"]
acme-encoder = "acme_ocm:make_driver"      # make_driver(settings) -> your driver
```

```bash
pip install acme-ocm                        # into the manager's environment
OCM_CARD_DRIVER=acme-encoder python3 manager/app.py
```

The card station then shows "Encoder · acme-encoder".

## Test your driver

- The reference: `Pm3Driver` in `driver.py` maps every operation to the
  Proxmark3 and back — read it as a worked example.
- The manager's whole test suite runs through this interface in CI
  (`OCM_TEST_VIA_DRIVER=1`), so every operation the manager uses is covered.
- [`tests/test_driver.py`](../manager/tests/test_driver.py) contains a
  minimal "toy" driver without any Proxmark — a starting point for yours.

## Security notes

- The driver receives **per-card diversified keys** in `auth` and `change_key`;
  it must not log or store them.
- Use AES and full (encrypted) communication where the operation says
  `encrypt` — the manager relies on it.
