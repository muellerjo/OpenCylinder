"""Holder-owned cards: free create for every organisation, optional holder PIN,
two separate installations on one card — and (advanced) DAM-issued cards."""

import re

import pytest

from conftest import HOSPITAL, Browser, make_user
from fakecard import FakeDesfire

UID = "04AABBCCDDEE80"
PIN = "482915"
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


def test_page_explains_the_holder_model(admin, hospital):
    html = admin.get("/t/hospital/sharing").text
    for s in ("The card belongs to its holder", "no one to ask, nothing to grant", "Suggest a PIN", "recommended",
              "Suggest leaving cards open", "anyone with a reader can erase the card",
              "What happens with a card", "A forgotten PIN"):
        assert s in html, s
    assert 'name="pin" value="1" checked' in html
    assert "no one to ask" in admin.get(f"/t/hospital/s/{hospital}").text


def test_write_with_pin_protects_the_card(admin, hospital, card):
    s = sara(admin, "hospital", hospital)
    html = station(admin, "hospital", "plan-user", site=hospital, person=s["id"])
    assert "Protect the card with a PIN" in html and 'value="pin" checked' in html
    assert "no one needs to be asked" in html
    assert "PIN must have at least 6" in station(admin, "hospital", "write-user", site=hospital, person=s["id"],
                                                 uid=UID, protect="pin", pin="123", pin2="123")
    html = station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID,
                   protect="pin", pin=PIN, pin2=PIN)
    assert "written and verified (create) and protected with the holder" in html
    assert card.locked and card.picc_settings == "0F" and "4F434F" in card.apps
    assert "holder&#39;s PIN" in html or "holder's PIN" in html
    # a stranger: can add his own application, cannot delete ours, cannot erase
    assert "created" in card.run("hf mfdes createapp --aid 123456 --ks1 0B --dstalgo aes --numkeys 1 --no-auth")
    refused = lambda out: "failed" in out or "denied" in out   # noqa: E731
    assert refused(card.run("hf mfdes deleteapp --aid 4F4331")) and "4F4331" in card.apps
    assert refused(card.run("hf mfdes formatpicc")) and card.apps
    # we: remove our OWN applications with their own keys, not the stranger's; erase needs the PIN
    station(admin, "hospital", "write-admin", site=hospital, uid=UID, kind="maintenance", valid_days="2", on_user_card="1")
    assert "Application 4F4341 removed" in station(admin, "hospital", "remove-app", uid=UID, aid="4F4341")
    assert "belongs to another organisation" in station(admin, "hospital", "remove-app", uid=UID, aid="123456")
    assert "use “Reset card” with the PIN" in station(admin, "hospital", "erase", uid=UID)
    # the holder's PIN: wrong PIN fails, right PIN resets to an empty factory card
    assert "Reset failed" in station(admin, "hospital", "pin/reset", uid=UID, pin="999999")
    assert card.apps
    assert "Card reset — empty" in station(admin, "hospital", "pin/reset", uid=UID, pin=PIN)
    assert not card.apps and not card.locked


def test_leave_open_and_pin_tools(admin, hospital, card):
    s = sara(admin, "hospital", hospital)
    station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID, protect="open")
    assert not card.locked and "4F434F" not in card.apps
    assert "Protect this card with a PIN" in station(admin, "hospital", "read")
    assert "Card protected" in station(admin, "hospital", "pin/protect", uid=UID, pin=PIN, pin2=PIN)
    assert "PIN changed" in station(admin, "hospital", "pin/change", uid=UID, pin=PIN, new="777888", new2="777888")
    assert "failed" in station(admin, "hospital", "pin/remove", uid=UID, pin=PIN).lower()   # old PIN no longer
    assert "PIN removed" in station(admin, "hospital", "pin/remove", uid=UID, pin="777888")
    assert not card.locked and "4F434F" not in card.apps and "4F4331" in card.apps        # apps stay


def test_two_separate_installations_share_one_card_without_grants(tmp_path, app, admin, hospital, card):
    """Hospital and EMS station each run their OWN manager. Nothing is exchanged at all."""
    from ocmanager.app import create_app
    from ocmanager.config import Settings
    s = sara(admin, "hospital", hospital)
    station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID, protect="pin", pin=PIN, pin2=PIN)

    app_b = create_app(Settings(data_dir=tmp_path / "ems", allow_dev_keys=False))
    app_b.state.card_reader = card                                     # the same physical card
    make_user(app_b, "ems", admin=True)
    b = Browser(app_b).login("ems")
    b.post("/platform/tenants", {"slug": "ems", "name": "EMS Station", "owner": "ems"})
    r = b.post("/t/ems/sites/import", files={"file": ("site.json", (HOSPITAL.parent / "ems-station" / "site.json").read_bytes())})
    site_b = int(re.search(r"/t/ems/s/(\d+)", str(r.url)).group(1))
    tom = b.api("GET", f"/t/ems/sites/{site_b}/people", params={"q": "Tom"}).json()[0]
    html = station(b, "ems", "plan-user", site=site_b, person=tom["id"])
    assert "no one needs to be asked" in html and "Protect the card with a PIN" not in html   # already protected
    assert "written and verified (create)" in station(b, "ems", "write-user", site=site_b, person=tom["id"], uid=UID)
    assert "belongs to another organisation" in station(b, "ems", "remove-app", uid=UID, aid="4F4331")
    kinds_a = {x["aid"]: x["kind"] for x in admin.api("POST", "/t/hospital/reader/inspect").json()["applications"]}
    kinds_b = {x["aid"]: x["kind"] for x in b.api("POST", "/t/ems/reader/inspect").json()["applications"]}
    assert kinds_a == {"4F4331": "user", "4F4332": "foreign", "4F434F": "info"}
    assert kinds_b == {"4F4331": "foreign", "4F4332": "user", "4F434F": "info"}
    # the HOLDER (not an organisation) can reset the card at either manager
    assert "Card reset" in station(b, "ems", "pin/reset", uid=UID, pin=PIN) and not card.apps


def test_card_closed_by_another_system(admin, hospital, card):
    """A card whose card master key is someone else's and that forbids free create: refused, nothing written."""
    card.picc_settings, card.picc = "0B", ("aes", "AB" * 16)
    s = sara(admin, "hospital", hospital)
    html = station(admin, "hospital", "plan-user", site=hospital, person=s["id"])
    assert "closed by another system" in html and "🔒 closed" in html
    assert "closed by another system" in station(admin, "hospital", "erase", uid=UID)
    assert not card.apps


def test_why_no_dam_is_explained_and_no_grant_ui_is_left(admin, hospital):
    html = admin.get("/t/hospital/sharing").text
    for t in ("Why OpenCylinder does not use DAM", "Delegated Application Management", "no issuer",
              "fill the card"):
        assert t in html, t
    for url in (f"/t/hospital/s/{hospital}", "/t/hospital/reader"):
        assert "grant file" not in admin.get(url).text.lower(), url
    assert admin.get(f"/t/hospital/s/{hospital}/partner-grants").status_code in (404, 405)
    assert admin.get("/t/hospital/sharing/grants/1.json").status_code == 404


def test_random_uid_hides_the_card_but_our_sites_still_find_it(tmp_path, app, admin, hospital, card):
    """SIMULATED card only — random UID is irreversible on a real one."""
    from ocmanager.app import create_app
    from ocmanager.config import Settings
    s = sara(admin, "hospital", hospital)
    station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID, protect="pin", pin=PIN, pin2=PIN)
    html = station(admin, "hospital", "read")
    assert "Switch on random UID" in html and "cannot be undone" in html
    assert "tick that you understand" in station(admin, "hospital", "pin/random-uid", uid=UID, pin=PIN)
    assert "Random UID is on" not in station(admin, "hospital", "pin/random-uid", uid=UID, pin="999999", confirm="1")
    assert not card.random_uid
    assert "Random UID is on" in station(admin, "hospital", "pin/random-uid", uid=UID, pin=PIN, confirm="1")
    assert card.random_uid
    # the anticollision UID is random now, but our site finds the real one via key 2
    pres = admin.get("/t/hospital/reader/presence").json()
    assert pres["uid"] == "RANDOM"
    html = station(admin, "hospital", "read")
    assert "random UID" in html and UID in html and "Switch on random UID" not in html
    apps = {a["aid"]: a for a in admin.api("POST", "/t/hospital/reader/inspect").json()["applications"]}
    assert apps["4F4331"]["kind"] == "user"
    assert "written and verified (update)" in station(admin, "hospital", "write-user", site=hospital,
                                                      person=s["id"], uid=UID)
    # a second, independent installation: needs the holder's PIN once to add its site
    app_b = create_app(Settings(data_dir=tmp_path / "ems", allow_dev_keys=False))
    app_b.state.card_reader = card
    make_user(app_b, "ems", admin=True)
    b = Browser(app_b).login("ems")
    b.post("/platform/tenants", {"slug": "ems", "name": "EMS Station", "owner": "ems"})
    r = b.post("/t/ems/sites/import", files={"file": ("site.json", (HOSPITAL.parent / "ems-station" / "site.json").read_bytes())})
    site_b = int(re.search(r"/t/ems/s/(\d+)", str(r.url)).group(1))
    tom = b.api("GET", f"/t/ems/sites/{site_b}/people", params={"q": "Tom"}).json()[0]
    html = station(b, "ems", "read")
    assert "real UID unknown" in html
    html = station(b, "ems", "plan-user", site=site_b, person=tom["id"])
    assert "holder&#39;s PIN is needed once" in html or "holder's PIN is needed once" in html
    assert 'name="holder_pin"' in html
    assert "wrong PIN" in station(b, "ems", "write-user", site=site_b, person=tom["id"], uid="RANDOM", holder_pin="999999")
    assert "written and verified (create)" in station(b, "ems", "write-user", site=site_b, person=tom["id"],
                                                      uid="RANDOM", holder_pin=PIN)
    assert "4F4332" in card.apps
    # from now on EMS finds the real UID through its own application, too
    assert UID in station(b, "ems", "read")


def test_random_uid_on_an_open_card_without_our_site_is_blocked(admin, hospital, card):
    card.random_uid = True
    s = sara(admin, "hospital", hospital)
    html = station(admin, "hospital", "read")
    assert UID in html                                           # an open card reveals it with the factory key
    card.picc_settings, card.picc = "0F", ("aes", "AB" * 16)     # closed: someone else's card key, no PIN info
    html = station(admin, "hospital", "plan-user", site=hospital, person=s["id"])
    assert "hides its UID" in html


def test_new_site_form_suggests_random_aids(admin, hospital):
    html = admin.get("/t/hospital/sites").text
    aids = re.findall(r'name="(?:admin_)?aid" required pattern="\[0-9A-Fa-f\]\{6\}" class="w-num mono" value="([0-9A-F]{6})"', html)
    assert len(aids) == 2 and aids[0] != aids[1] and not any(a[0] in "F0" for a in aids)


def test_privacy_section_is_visible_on_open_cards_too(admin, hospital, card):
    s = sara(admin, "hospital", hospital)
    station(admin, "hospital", "write-user", site=hospital, person=s["id"], uid=UID, protect="open")
    html = station(admin, "hospital", "read")
    assert "Privacy: hide the card" in html and "Protect the card with a PIN first" in html
    assert "Switch on random UID</button>" not in html
