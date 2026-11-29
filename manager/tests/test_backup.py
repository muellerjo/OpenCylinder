"""Backup = database (.zip) + key file, separately; restore checks both before touching anything."""

import io
import zipfile

import pytest
from conftest import PW

from ocmanager.config import Settings
from ocmanager.core import backup as BK


def test_backup_page_and_downloads(app, admin, hospital, tmp_path):
    html = admin.get("/platform/backup").text
    assert "two different places" in html and "Download database backup" in html
    r = admin.c.get("/platform/backup/database.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert set(z.namelist()) == {"ocmanager.db", "manifest.json"}
    assert b"master" not in z.read("manifest.json")
    # key file: only with the password
    r = admin.c.post("/platform/backup/key", data={"password": "wrong", "csrf_token": admin.token})
    assert "Wrong password" in r.text
    r = admin.c.post("/platform/backup/key", data={"password": PW, "csrf_token": admin.token})
    assert r.status_code == 200 and "ocm-key-" in r.headers["content-disposition"]
    assert r.text.strip() == (tmp_path / "master.key").read_text().strip()
    audit = admin.get("/platform/audit").text
    assert "platform.backup_key" in audit or "backup" in audit.lower()

def test_backup_page_is_for_platform_admins_only(app, admin, hospital):
    from conftest import Browser, make_user
    make_user(app, "bob")
    bob = Browser(app).login("bob")
    assert bob.c.get("/platform/backup").status_code in (401, 403)
    assert bob.c.get("/platform/backup/database.zip").status_code in (401, 403)


def test_restore_checks_key_and_moves_old_data_aside(app, admin, hospital, tmp_path):
    st = app.state.settings
    z = BK.make_backup(st, tmp_path / "out")
    key = BK.write_key_file(st, tmp_path / "usb")
    info = BK.check(z, key)
    assert info["sites"] == 1 and info["secrets_checked"] >= 5
    # a wrong key is refused before anything changes
    other = tmp_path / "other.key"
    other.write_text("11" * 32)
    with pytest.raises(BK.BackupError, match="wrong key"):
        BK.check(z, other)
    with pytest.raises(BK.BackupError, match="not a backup"):
        BK.check(tmp_path / "usb" / key.name, key)
    # restore into a fresh installation directory
    new = Settings(data_dir=tmp_path / "new", allow_dev_keys=True)
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "ocmanager.db").write_text("old")
    (tmp_path / "new" / "master.key").write_text("22" * 32)
    out = BK.restore(new, z, key)
    aside = tmp_path / "new" / out["previous_data"].split("/")[-1]
    assert (aside / "ocmanager.db").read_text() == "old" and (aside / "master.key").exists()
    # the restored installation starts and still decrypts its site keys
    from ocmanager.app import create_app
    from conftest import Browser
    app2 = create_app(new)
    b = Browser(app2).login("alice")
    assert "4F4331" in b.get("/t/hospital/sites").text
    r = b.c.get("/t/hospital/s/1/export.json")
    assert r.status_code == 200
