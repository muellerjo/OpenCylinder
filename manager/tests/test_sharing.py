"""Shared cards (DAM): card owner, grants, site modes, writing into slots — and two
separate installations using the same card without exchanging anything but a grant."""

import json
import re

import pytest

from conftest import HOSPITAL, PW, Browser, make_user
from fakecard import FakeDesfire

UID = "04AABBCCDDEE80"
H = lambda b: {"HX-Request": "true", "X-CSRF-Token": b.token}   # noqa: E731


def station(b, tenant, action, **form):
    r = b.c.post(f"/t/{tenant}/reader/{action}", data=form, headers=H(b))
    assert r.status_code == 200, r.text[:300]
    return r.text


def sara(b, tenant, site):
    return b.api("GET", f"/t/{tenant}/sites/{site}/people", params={"q": "2001"}).json()[0]


@pytest.fixture
def card(app, hospital):
    c = FakeDesfire(UID)
    app.state.card_reader = c
    return c


def test_page_explains_the_choice(admin, hospital):
    html = admin.get("/t/hospital/sharing").text
    for s in ("One card. Many organisations. No vendor.", "Open cards", "we hand them out",
              "a partner hands them out", "erase the card", "cannot read"):
        assert s in html, s
    site = admin.get(f"/t/hospital/s/{hospital}").text
    assert "How this site gets onto cards" in site and "open cards" in site


def test_owner_grants_and_writes_into_its_own_slot(admin, hospital, card):
    admin.post("/t/hospital/sharing/owner", {"dev_keys": "1"})
    admin.post(f"/t/hospital/s/{hospital}/card-mode", {"mode": "dam_owner"})
    assert "shared cards, own slot 1" in admin.get(f"/t/hospital/s/{hospital}").text
    s = sara(admin, "hospital", hospital)
    # not prepared yet -> the card refuses the slot, nothing changes
    html = station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID)
    assert "Shared-card slot refused" in html and not card.apps
    assert "createapp" not in " ".join(card.log)
    html = station(admin, "hospital", "prepare", uid=UID)
    assert "Card prepared for shared use" in html and card.dam[0x10] != "00" * 16
    assert "already set" in station(admin, "hospital", "prepare", uid=UID)          # idempotent
    html = station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID)
    assert "written and verified (create)" in html and card.slots == {1: "4F4331"}
    assert any(c.startswith("hf mfdes createdelegateapp") for c in card.log)
    a = admin.api("POST", "/t/hospital/reader/inspect").json()["applications"][0]
    assert a["person"] == "Sara Yilmaz" and a["problems"] == []


def test_grant_file_has_no_owner_secret_keys(admin, hospital):
    admin.post("/t/hospital/sharing/owner", {"dev_keys": "1"})
    r = admin.post("/t/hospital/sharing/grants", {"label": "EMS Station North", "aid": "4F4332", "quota": "16"})
    assert "Grant for EMS Station North — slot 1" in r.text
    gid = re.search(r"/sharing/grants/(\d+)\.json", r.text).group(1)
    doc = admin.get(f"/t/hospital/sharing/grants/{gid}.json").json()
    assert doc["format"] == "opencylinder-dam-grant/1" and doc["aid"] == "4F4332" and doc["dam_slot"] == 1
    from ocmanager.protocol.dam import DEV_DAM_ENC_KEY, DEV_DAM_MAC_KEY
    assert DEV_DAM_MAC_KEY not in json.dumps(doc) and DEV_DAM_ENC_KEY not in json.dumps(doc)
    assert "already has a slot" in admin.post("/t/hospital/sharing/grants",
                                              {"label": "again", "aid": "4F4332", "quota": "16"}).text


def test_two_separate_installations_share_one_card(tmp_path, app, admin, hospital, card):
    """Hospital (installation A) owns the cards; the EMS station runs its OWN manager (B).
    The only thing that travels from A to B is the grant file."""
    from ocmanager.app import create_app
    from ocmanager.config import Settings
    # A: card owner, its own site in slot 1, a slot for the EMS station
    admin.post("/t/hospital/sharing/owner", {"dev_keys": "1"})
    admin.post(f"/t/hospital/s/{hospital}/card-mode", {"mode": "dam_owner"})
    r = admin.post("/t/hospital/sharing/grants", {"label": "EMS Station North", "aid": "4F4332", "quota": "16"})
    gid = re.search(r"/sharing/grants/(\d+)\.json", r.text).group(1)
    grant_file = admin.get(f"/t/hospital/sharing/grants/{gid}.json").text
    station(admin, "hospital", "prepare", uid=UID)
    s = sara(admin, "hospital", hospital)
    station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID)

    # B: a completely separate installation (own database, own keys)
    app_b = create_app(Settings(data_dir=tmp_path / "ems", allow_dev_keys=True))
    app_b.state.card_reader = card                                     # the same physical card
    make_user(app_b, "ems", admin=True)
    b = Browser(app_b).login("ems")
    b.post("/platform/tenants", {"slug": "ems", "name": "EMS Station", "owner": "ems"})
    r = b.post("/t/ems/sites/import", files={"file": ("site.json", (HOSPITAL.parent / "ems-station" / "site.json").read_bytes()),
                                             "dev_pem": ("k.pem", (HOSPITAL.parent / "ems-station" / "dev_management_key.pem").read_bytes())})
    site_b = int(re.search(r"/t/ems/s/(\d+)", str(r.url)).group(1))
    assert "this grant is for application" in b.post(f"/t/ems/s/{site_b}/card-mode",
                                                     {"mode": "dam_guest", "grant": grant_file.replace("4F4332", "4F4339")}).text
    html = b.post(f"/t/ems/s/{site_b}/card-mode", {"mode": "dam_guest", "grant": grant_file}).text
    assert "slot 2 granted by St. Example" in html                     # slot 1 = the hospital's own site
    tom = b.api("GET", f"/t/ems/sites/{site_b}/people", params={"q": "Tom"}).json()[0]
    html = station(b, "ems", "write-user", site=site_b, person=tom["id"], uid=UID)
    assert "written and verified (create)" in html
    assert card.slots == {1: "4F4331", 2: "4F4332"}

    # each installation sees its own application, the other one as foreign — and nothing was erased
    ra = admin.api("POST", "/t/hospital/reader/inspect").json()
    rb = b.api("POST", "/t/ems/reader/inspect").json()
    kinds_a = {x["aid"]: x["kind"] for x in ra["applications"]}
    kinds_b = {x["aid"]: x["kind"] for x in rb["applications"]}
    assert kinds_a == {"4F4331": "user", "4F4332": "foreign"}
    assert kinds_b == {"4F4331": "foreign", "4F4332": "user"}
    assert "hf mfdes formatpicc" not in card.log


def test_guest_grant_from_another_owner_is_refused_by_the_card(tmp_path, admin, hospital, card):
    """A grant made with different owner keys cannot create an app on this owner's cards."""
    admin.post("/t/hospital/sharing/owner", {"dev_keys": "1"})
    station(admin, "hospital", "prepare", uid=UID)                     # card belongs to the hospital
    from ocmanager.protocol import dam as D
    from ocmanager.protocol.an10922 import aid_wire
    foreign = D.grant(aid_wire("4F4331"), 5, 16, D.KS1, D.KS2, bytes(16), enc_key=bytes(range(16)),
                      mac_key=bytes(range(16, 32)))
    doc = {"aid": "4F4331", "dam_slot": 5, "quota_blocks": 16, "ks1": "0B", "ks2": "83",
           "dam_auth_key": D.DEV_DAM_AUTH_KEY, **foreign, "owner": "someone else"}
    admin.post(f"/t/hospital/s/{hospital}/card-mode", {"mode": "dam_guest", "grant": json.dumps(doc)})
    s = sara(admin, "hospital", hospital)
    html = station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID)
    assert "Shared-card slot refused" in html and "4F4331" not in card.apps


def test_new_site_form_suggests_random_aids(admin, hospital):
    html = admin.get("/t/hospital/sites").text
    aids = re.findall(r'name="(?:admin_)?aid" required pattern="\[0-9A-Fa-f\]\{6\}" class="w-num mono" value="([0-9A-F]{6})"', html)
    assert len(aids) == 2 and aids[0] != aids[1] and not any(a[0] in "F0" for a in aids)
