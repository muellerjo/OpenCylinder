# Software bill of materials (SBOM)

Every release tag gets a **CycloneDX 1.5** SBOM per component, built by CI
([`.github/workflows/sbom.yml`](../.github/workflows/sbom.yml)) and attached to
the workflow run. Locally:

```bash
manager/.venv/bin/python tools/sbom.py --out sbom/
```

| File | Content |
|---|---|
| `opencylinder-manager.cdx.json` | every Python package the manager installs, with version and licence (33 today) |
| `opencylinder-firmware.cdx.json` | the PlatformIO platform and the libraries pinned in `firmware/platformio.ini` |
| `opencylinder-libopencylinder.cdx.json` | no third-party dependencies |

## Licences at a glance (2026-11-29)

| Component | Third-party licences | Note for manufacturers |
|---|---|---|
| `libopencylinder` | none | MIT only — nothing else to comply with |
| manager | MIT, BSD-3-Clause, Apache-2.0, PSF-2.0, MIT-0 | permissive only, no copyleft |
| bench firmware (ESP32-C3) | ESP-IDF (Apache-2.0), mbedTLS (Apache-2.0), **Arduino core for ESP32 (LGPL-2.1)**, M5Stack libraries (MIT) | the LGPL part concerns only the bench firmware; the production firmware is planned on Zephyr (Apache-2.0) |

The licences come from each package's own metadata; check the SBOM of the
release you use. The EU Cyber Resilience Act expects manufacturers to keep an
SBOM for their products — these files are a starting point for the parts that
come from OpenCylinder.
