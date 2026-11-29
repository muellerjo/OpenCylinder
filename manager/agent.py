#!/usr/bin/env python3
"""Encoder agent — lend this PC's Proxmark3 to an OpenCylinder Manager on a server:

    python3 manager/agent.py --server https://manager.example.org --token ocm_…

The token is an API token of YOUR account (Account & API tokens). The card
station you open in the browser then uses this Proxmark3. Ctrl+C stops it.
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))
try:
    import cryptography  # noqa: F401
except ImportError:
    venv_py = HERE / ".venv" / "bin" / "python"
    if venv_py.exists() and Path(sys.prefix).resolve() != (HERE / ".venv").resolve():
        os.execv(str(venv_py), [str(venv_py), __file__, *sys.argv[1:]])
    sys.exit("missing packages — run once:\n"
             f"  python3 -m venv {HERE}/.venv && {HERE}/.venv/bin/pip install -r {HERE}/requirements.txt")

from ocmanager.cli import main  # noqa: E402

main(["agent", *sys.argv[1:]])
