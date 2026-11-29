#!/usr/bin/env python3
"""Software bill of materials (CycloneDX 1.5 JSON) for the OpenCylinder components.

    python3 tools/sbom.py --out sbom/            # writes one file per component

- manager: the installed Python distributions the manager needs (run it in the
  environment where the manager is installed, e.g. manager/.venv/bin/python),
  with versions and licences from their metadata;
- firmware: the PlatformIO platform and libraries pinned in firmware/platformio.ini;
- libopencylinder: no third-party dependencies.

Standard library only, so it runs anywhere. CI attaches the result to every
release (.github/workflows/sbom.yml).
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _doc(name: str, version: str, components: list[dict], deps: list[dict], licence="MIT") -> dict:
    ref = f"pkg:github/muellerjo/OpenCylinder#{name}@{version}"
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tools": [{"vendor": "OpenCylinder", "name": "tools/sbom.py"}],
            "component": {"type": "application" if name != "libopencylinder" else "library", "bom-ref": ref,
                          "name": f"opencylinder-{name}", "version": version,
                          "licenses": [{"license": {"id": licence}}],
                          "externalReferences": [{"type": "vcs", "url": "https://github.com/muellerjo/OpenCylinder"}]},
        },
        "components": components,
        "dependencies": [{"ref": ref, "dependsOn": [c["bom-ref"] for c in components]}] + deps,
    }


def _version(path: Path) -> str:
    return path.read_text().strip() if path.exists() else "0.0.0"


# ------------------------------------------------------------------ manager (Python)

def _reqs(reqs: list[str] | None, extras: frozenset = frozenset()) -> list[tuple[str, frozenset]]:
    """(name, requested extras) for each requirement that applies (optional extras only when requested)."""
    out = []
    for r in reqs or []:
        req, _, marker = r.partition(";")
        em = re.search(r"extra\s*==\s*['\"]([^'\"]+)['\"]", marker)
        if em and em.group(1) not in extras:
            continue
        m = re.match(r"\s*([A-Za-z0-9_.\-]+)\s*(?:\[([^\]]*)\])?", req)
        if m:
            out.append((m.group(1), frozenset(x.strip() for x in (m.group(2) or "").split(",") if x.strip())))
    return out


def _norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def _licence(dist) -> str:
    lic = dist.metadata.get("License-Expression") or ""
    if not lic:
        lic = dist.metadata.get("License") or ""
        if len(lic) > 60 or "\n" in lic:
            lic = ""
    if not lic:
        cls = [c.split("::")[-1].strip() for c in dist.metadata.get_all("Classifier") or [] if c.startswith("License ::")]
        lic = " OR ".join(cls)
    return lic


def manager_sbom() -> dict:
    todo = _reqs((ROOT / "manager" / "requirements.txt").read_text().splitlines())
    seen: dict[str, metadata.Distribution] = {}
    extras_of: dict[str, frozenset] = {}
    while todo:
        name, extras = todo.pop()
        key = _norm(name)
        if key in seen and extras <= extras_of[key]:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue                                     # not installed here (other platform)
        seen[key] = dist
        extras_of[key] = extras_of.get(key, frozenset()) | extras
        todo += _reqs(dist.requires, extras_of[key])
    comps, deps = [], []
    for key, dist in sorted(seen.items()):
        ref = f"pkg:pypi/{key}@{dist.version}"
        c = {"type": "library", "bom-ref": ref, "name": dist.metadata["Name"], "version": dist.version, "purl": ref}
        lic = _licence(dist)
        if lic:
            c["licenses"] = [{"license": {"name": lic}}]
        comps.append(c)
        sub = sorted({f"pkg:pypi/{_norm(n)}@{seen[_norm(n)].version}"
                      for n, _ in _reqs(dist.requires, extras_of[key]) if _norm(n) in seen})
        if sub:
            deps.append({"ref": ref, "dependsOn": sub})
    return _doc("manager", _version(ROOT / "manager" / "VERSION"), comps, deps)


# ------------------------------------------------------------------ firmware (PlatformIO)

def firmware_sbom() -> dict:
    ini = (ROOT / "firmware" / "platformio.ini").read_text()
    comps = []
    m = re.search(r"^platform\s*=\s*(\S+)\s*@\s*(\S+)", ini, re.M)
    if m:
        comps.append({"type": "framework", "bom-ref": f"platformio/{m.group(1)}@{m.group(2)}",
                      "name": f"platformio/{m.group(1)}", "version": m.group(2),
                      "description": "PlatformIO platform: ESP-IDF / Arduino-ESP32 toolchain, includes mbedTLS"})
    block = re.search(r"^lib_deps\s*=\s*\n((?:[ \t]+\S.*\n)+)", ini, re.M)
    for line in (block.group(1).splitlines() if block else []):
        line = line.strip()
        lm = re.match(r"([\w.\-]+)/([\w.\-]+)\s*@\s*(\S+)", line)
        if lm:
            owner, lib, ver = lm.groups()
            ref = f"platformio/{owner}/{lib}@{ver}"
            comps.append({"type": "library", "bom-ref": ref, "name": f"{owner}/{lib}", "version": ver,
                          "externalReferences": [{"type": "distribution",
                                                  "url": f"https://registry.platformio.org/libraries/{owner}/{lib}"}]})
    return _doc("firmware", _version(ROOT / "firmware" / "VERSION"), comps, [])


def lib_sbom() -> dict:
    return _doc("libopencylinder", "0.1.0", [], [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("sbom"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for name, fn in (("manager", manager_sbom), ("firmware", firmware_sbom), ("libopencylinder", lib_sbom)):
        doc = fn()
        p = a.out / f"opencylinder-{name}.cdx.json"
        p.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"{p}: {len(doc['components'])} components")


if __name__ == "__main__":
    main()
