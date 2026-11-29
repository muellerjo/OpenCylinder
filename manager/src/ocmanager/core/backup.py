"""Backup and restore: the database and the key, stored SEPARATELY.

A backup is two files:

  ocm-backup-<time>.zip   the database (consistent SQLite snapshot) + manifest.json
  ocm-key-<fingerprint>.key  the key-encryption key (data/master.key)

The database alone reveals no site key (they are sealed with the key); the key
alone is useless. Keep them apart, e.g. the zip on the NAS and the key on a USB
stick in a safe. Without the key a backup can NOT be restored, and the
manifest names the key's fingerprint so the right one is easy to find.

Restore (manager stopped): checks the zip, checks that the key fingerprint
matches AND that the key really opens the site secrets in the backup, moves the
current data aside to data/before-restore-<time>/, then puts the backup in
place. Nothing is deleted.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .. import __version__
from .vault import Vault, load_or_create_key_file

FORMAT = "opencylinder-manager-backup/1"


class BackupError(Exception):
    pass


def fingerprint(kek: bytes) -> str:
    return hashlib.sha256(b"OpenCylinder KEK fingerprint" + kek).hexdigest()[:12]


def _sqlite_path(settings) -> Path:
    url = settings.db_url
    if not url.startswith("sqlite:///"):
        raise BackupError("backups from the manager cover SQLite only — for PostgreSQL use pg_dump "
                          "(and back up the key file all the same)")
    return Path(url[len("sqlite:///"):])


def kek(settings) -> tuple[bytes, bool]:
    """(key, from_file). A key from OCM_MASTER_KEY is backed up wherever it was set."""
    if settings.master_key:
        return bytes.fromhex(settings.master_key), False
    return load_or_create_key_file(settings.data_dir / "master.key", 32), True


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _snapshot(src: Path, dst: Path):
    """Consistent copy of a live SQLite database (online backup API, WAL included)."""
    with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as s, sqlite3.connect(dst) as d:
        s.backup(d)


def _revision(db_file: Path) -> str | None:
    with sqlite3.connect(f"file:{db_file}?mode=ro", uri=True) as c:
        try:
            row = c.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.OperationalError:
            return None
    return row[0] if row else None


def make_backup(settings, out_dir: Path) -> Path:
    """Write ocm-backup-<time>.zip into out_dir; returns its path. The key is separate (key_file)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    key, _ = kek(settings)
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "ocmanager.db"
        _snapshot(_sqlite_path(settings), snap)
        manifest = {"format": FORMAT, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "manager_version": __version__, "schema_revision": _revision(snap),
                    "key_fingerprint": fingerprint(key),
                    "note": "Restore needs the key file ocm-key-" + fingerprint(key) + ".key (kept separately)."}
        out = out_dir / f"ocm-backup-{_stamp()}.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "ocmanager.db")
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
    return out


def key_file_text(settings) -> tuple[str, str]:
    """(file name, content) of the key file for the separate download."""
    key, _ = kek(settings)
    return f"ocm-key-{fingerprint(key)}.key", key.hex() + "\n"


def write_key_file(settings, out_dir: Path) -> Path:
    name, text = key_file_text(settings)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / name
    p.write_text(text)
    p.chmod(0o600)
    return p


def _read_key(key_file: Path) -> bytes:
    try:
        k = bytes.fromhex(key_file.read_text().strip())
    except ValueError:
        raise BackupError(f"{key_file} is not a key file") from None
    if len(k) != 32:
        raise BackupError(f"{key_file} is not a key file (wrong length)")
    return k


def check(backup_zip: Path, key_file: Path) -> dict:
    """Is this backup restorable with this key? Returns the manifest (+ counts); raises BackupError."""
    try:
        z = zipfile.ZipFile(backup_zip)
    except (zipfile.BadZipFile, FileNotFoundError) as e:
        raise BackupError(f"not a backup file: {e}") from None
    with z, tempfile.TemporaryDirectory() as tmp:
        names = set(z.namelist())
        if not {"ocmanager.db", "manifest.json"} <= names:
            raise BackupError("not an OpenCylinder manager backup (ocmanager.db / manifest.json missing)")
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("format") != FORMAT:
            raise BackupError(f"unknown backup format {manifest.get('format')!r}")
        key = _read_key(key_file)
        if fingerprint(key) != manifest.get("key_fingerprint"):
            raise BackupError(f"wrong key: this backup needs ocm-key-{manifest.get('key_fingerprint')}.key, "
                              f"the file given is ocm-key-{fingerprint(key)}")
        z.extract("ocmanager.db", tmp)
        db = Path(tmp) / "ocmanager.db"
        vault = Vault(key)
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("the database in the backup is damaged")
            rows = c.execute("SELECT site_id, name, blob FROM site_secret").fetchall()
            sites = c.execute("SELECT COUNT(*) FROM site").fetchone()[0]
        try:
            for site_id, name, blob in rows:
                vault.open(blob, f"site:{site_id}:{name}")
        except Exception:  # noqa: BLE001
            raise BackupError("the key does not open the site keys in this backup") from None
    return {**manifest, "sites": sites, "secrets_checked": len(rows)}


def restore(settings, backup_zip: Path, key_file: Path) -> dict:
    """Put a backup in place (manager must be stopped). The current data is moved aside, not deleted."""
    info = check(backup_zip, key_file)
    if settings.master_key:
        raise BackupError("this installation takes its key from OCM_MASTER_KEY — set it to the backup's key "
                          "and restore the database file by hand")
    db_path = _sqlite_path(settings)
    data = settings.data_dir
    aside = data / f"before-restore-{_stamp()}"
    aside.mkdir(parents=True)
    for p in [db_path, Path(str(db_path) + "-wal"), Path(str(db_path) + "-shm"), data / "master.key"]:
        if p.exists():
            shutil.move(str(p), aside / p.name)
    with zipfile.ZipFile(backup_zip) as z:
        z.extract("ocmanager.db", db_path.parent)
    key = data / "master.key"
    key.write_text(_read_key(key_file).hex() + "\n")
    key.chmod(0o600)
    return {**info, "previous_data": str(aside)}
