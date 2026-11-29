"""Card station flows against a simulated DESFire card (fakecard.FakeDesfire)."""

import pytest

from fakecard import FakeDesfire

UID, UID2 = "04AABBCCDDEE80", "04112233445566"


@pytest.fixture
def card(app, hospital):
    c = FakeDesfire(UID)
    app.state.card_reader = c
    return c


def api(admin, method, path, **kw):
    return admin.api(method, f"/t/hospital{path}", **kw)


def person(admin, site, q):
    return api(admin, "GET", f"/sites/{site}/people", params={"q": q}).json()[0]


def station(admin, action, **form):
    r = admin.c.post(f"/t/hospital/reader/{action}", data=form,
                     headers={"HX-Request": "true", "HX-Target": "station", "X-CSRF-Token": admin.token})
    assert r.status_code == 200, r.text[:300]
    return r.text


def inspect(admin):
    return api(admin, "POST", "/reader/inspect").json()


def test_station_page_and_detection(admin, hospital, card):
    html = admin.get("/t/hospital/reader").text
    assert "Card station" in html and 'data-read="no"' in html
    assert admin.c.get("/t/hospital/reader/presence").json() == {"busy": False, "uid": UID}
    html = station(admin, "read")
    assert UID in html and "Empty card" in html


def test_write_new_card_without_format(admin, hospital, card):
    card.apps["F51001"] = {"keys": {}, "files": {}, "free": set()}          # someone else's application
    sara = person(admin, hospital, "Sara")
    html = station(admin, "plan-user", site=hospital, person=sara["id"])
    assert "adds the site application" in html and "F51001" in html
    html = station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    assert "written and verified (create)" in html
    assert "hf mfdes formatpicc" not in card.log                            # nothing erased
    r = inspect(admin)
    assert set(r["aids"]) == {"F51001", "4F4331"}
    a = next(x for x in r["applications"] if x["aid"] == "4F4331")
    assert a["person"] == "Sara Yilmaz" and a["problems"] == [] and 4 in a["opens_now"]
    cred = person(admin, hospital, "Sara")["credentials"][0]
    assert cred["card_uid"] == UID


def test_update_in_place_and_card_reuse(admin, hospital, card):
    sara, max_ = person(admin, hospital, "Sara"), person(admin, hospital, "Max Huber")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    # Sara's rights change -> "Update this card" -> update in place, keys untouched
    admin.post(f"/t/hospital/s/{hospital}/people/{sara['id']}", {"name": "Sara Yilmaz", "roles[]": "doctor"})
    assert "Update this card" in station(admin, "read")
    card.log.clear()
    html = station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    assert "written and verified (update)" in html
    assert not any("createapp" in c or "changekey" in c for c in card.log)
    assert inspect(admin)["applications"][0]["problems"] == []
    # the same card is given to Max: Sara's credential is retired
    html = station(admin, "plan-user", site=hospital, person=max_["id"])
    assert "this card belongs to Sara Yilmaz" in html
    station(admin, "write-user", site=hospital, person=max_["id"], uid=UID)
    assert inspect(admin)["applications"][0]["person"] == "Max Huber"
    assert person(admin, hospital, "Sara")["credentials"][0]["status"] == "retired"


def test_replace_lost_card(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    card = FakeDesfire(UID2)                                                # a new blank card
    admin.c.app.state.card_reader = card
    html = station(admin, "plan-user", site=hospital, person=sara["id"])
    assert "already has card 2001 on another card" in html and "Replace old card and write" in html
    html = station(admin, "write-user", site=hospital, person=sara["id"], uid=UID2)
    assert "confirm replacing" in html                                      # not without the explicit choice
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID2, replace="1")
    creds = {c["number"]: c for c in person(admin, hospital, "Sara")["credentials"]}
    assert creds[2001]["status"] == "blacklisted"
    new = [c for c in creds.values() if c["status"] == "active"][0]
    assert new["card_uid"] == UID2 and inspect(admin)["applications"][0]["credential_id"] == new["number"]
    assert 2001 in [b["credential_id"] for b in api(admin, "GET", f"/sites/{hospital}/blacklist").json()]


def test_person_without_credential_gets_one(admin, hospital, card):
    admin.post(f"/t/hospital/s/{hospital}/people", {"name": "New Nurse", "roles[]": "nurse-ward-1"})
    p = person(admin, hospital, "New Nurse")
    assert p["credentials"] == []
    assert "a new credential number is assigned" in station(admin, "plan-user", site=hospital, person=p["id"])
    station(admin, "write-user", site=hospital, person=p["id"], uid=UID)
    assert inspect(admin)["applications"][0]["person"] == "New Nurse"


def test_wrong_card_and_foreign_keys_are_refused(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    html = station(admin, "write-user", site=hospital, person=sara["id"], uid=UID2)
    assert "a different card is on the reader" in html and not card.apps
    card.apps["4F4331"] = {"keys": {0: "11" * 16, 1: "22" * 16, 2: ZERO_}, "files": {0: bytearray(16), 1: bytearray(128)},
                           "free": set()}
    html = station(admin, "plan-user", site=hospital, person=sara["id"])
    assert "written with other keys" in html and "cannot be used here" in html


ZERO_ = "00" * 16


def test_failed_write_changes_nothing(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    real = card.run

    def broken(c):
        return "[!] Write data file error: RF lost" if c.startswith("hf mfdes write") else real(c)
    card.run = broken
    html = station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    assert "Writing failed" in html
    assert person(admin, hospital, "Sara")["credentials"][0]["card_uid"] is None


def test_maintenance_and_lock_cards_and_tools(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    html = station(admin, "write-admin", site=hospital, uid=UID, kind="maintenance", valid_days="2")
    assert "this card is a user card" in html and "4F4341" not in card.apps
    html = station(admin, "write-admin", site=hospital, uid=UID, kind="maintenance", valid_days="2", on_user_card="1")
    assert "Maintenance card written and verified" in html
    a = next(x for x in inspect(admin)["applications"] if x["kind"] == "admin")
    assert a["problems"] == []
    html = station(admin, "remove-app", uid=UID, aid="4F4341")
    assert "Application 4F4341 removed" in html and "4F4341" not in card.apps

    # commissioning card for a registered lock, on a fresh card
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    pub = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.CompressedPoint).hex().upper()
    lk = api(admin, "POST", f"/sites/{hospital}/locks", json={"qr": f"OC1:00000000000000AB:{pub}"}).json()
    html = station(admin, "read", site=hospital, lock=lk["id"], kind="commissioning", door="4")
    assert "panel focus" in html
    html = station(admin, "erase", uid=UID)
    assert "Card erased" in html and not card.apps
    html = station(admin, "write-admin", uid=UID, kind="commissioning", lock=lk["id"], door="4", valid_days="1")
    assert "Commissioning card written and verified" in html
    c = inspect(admin)["applications"][0]
    assert c["kind"] == "commissioning" and c["problems"] == [] and c["bundle"]["target_device"] == "00000000000000AB"
    assert api(admin, "GET", f"/sites/{hospital}/locks/{lk['id']}").json()["state"] == "commissioning"


def test_people_search_and_prefill(admin, hospital, card):
    html = admin.get(f"/t/hospital/reader/people?q=sar&site={hospital}").text
    assert "Sara Yilmaz" in html and "plan-user" in html
    sara = person(admin, hospital, "Sara")
    html = station(admin, "read", site=hospital, person=sara["id"])          # coming from the person page
    assert "Sara Yilmaz → this card" in html


def test_auditor_cannot_write(app, admin, hospital, card):
    from conftest import Browser, make_user
    make_user(app, "aud")
    admin.post("/t/hospital/members", {"username": "aud", "role": "auditor"})
    aud = Browser(app).login("aud")
    sara = person(admin, hospital, "Sara")
    html = station(aud, "write-user", site=hospital, person=sara["id"], uid=UID)
    assert "lacks &#39;cards.issue&#39;" in html and not card.apps


def test_writable_people_list(admin, hospital, card):
    import re
    html = station(admin, "read")
    names = re.findall(r'<span class="pick-name"><b>([^<]+)</b>', html)
    assert names[0] == "Eva Brandt"                                    # blacklisted card -> needs a new card
    assert "needs a new card" in html and "card not written yet" in html
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    hits = admin.get(f"/t/hospital/reader/people?q=Sara&site={hospital}").text
    assert "card written" in hits
    admin.post(f"/t/hospital/s/{hospital}/people/{sara['id']}", {"name": "Sara Yilmaz", "roles[]": "doctor"})
    assert "changed since written" in admin.get(f"/t/hospital/reader/people?q=Sara&site={hospital}").text
    # structured facts on the read side
    html = station(admin, "read")
    for label in ("Holder", "Credential", "Valid until", "Written", "Up to date", "Card UID", "Rights", "Opens now"):
        assert f"<dt>{label}</dt>" in html
    assert "rights or expiry changed since" in html


def test_list_marks_the_person_on_this_card(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    html = station(admin, "read")
    assert "on this card" in html
    assert "on this card" in admin.get(f"/t/hospital/reader/people?q=Sara&site={hospital}&uid={UID}").text


def test_chip_details_and_raw_data(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    html = station(admin, "read")
    for s in ("genuine NXP chip", "33.0 ( DESFire EV3 )", "bytes free", "week 34 / 2025", "Raw reader output",
              "Files and raw data", "key1 key0 key0 key0", "Size 128"):
        assert s in html, s
    assert "0000  01 03 00 00 D1 07" in html                    # file 00 header as hex dump
    assert "all 00 (unused)" in html                            # unused access-list entries folded


def test_gated_admin_button_and_busy_labels(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    html = station(admin, "read")
    assert 'id="write-maint" disabled' in html and 'data-enables="#write-maint"' in html
    assert 'data-busy="Writing the maintenance card' in html
    card.apps.clear()                                           # an empty card: nothing to warn about
    html = station(admin, "read")
    assert 'id="write-maint" disabled' not in html


def test_truncated_read_does_not_break_the_page(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    real = card.run

    def short(c):                     # file 00 comes back with only 4 bytes (card moved / port busy)
        out = real(c)
        if c.startswith("hf mfdes read") and "--fid 00" in c:
            return "\n".join(out.splitlines()[:3]) + "\n[=]   0/0x00 | 01 03 00 00 | ...."
        return out
    card.run = short
    html = station(admin, "read")
    assert "read incomplete" in html and "Chip" in html


def test_application_chips_link_to_details(admin, hospital, card):
    import re
    card.apps["F51001"] = {"keys": {}, "files": {}, "free": set()}            # someone else's
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    html = station(admin, "read")
    chips = {aid: cls for cls, aid in re.findall(r'<a class="appchip (\w+)[^"]*"\s+href="#app-(\w+)"', html)}
    assert chips == {"F51001": "foreign", "4F4331": "ours"}
    assert 'id="app-4F4331"' in html and 'id="app-F51001"' in html
    assert "1 of 2 yours" in html and "User card · St. Example Hospital" in html


def test_user_card_with_admin_app_opens_nothing(admin, hospital, card):
    sara = person(admin, hospital, "Sara")
    station(admin, "write-user", site=hospital, person=sara["id"], uid=UID)
    station(admin, "write-admin", site=hospital, uid=UID, kind="maintenance", valid_days="2", on_user_card="1")
    r = inspect(admin)
    u = next(a for a in r["applications"] if a["kind"] == "user")
    assert u["opens_now"] == [] and "opens NO door" in u["problems"][0]
    html = station(admin, "read")
    assert "Remove 4F4341 so the card opens doors again" in html
    station(admin, "remove-app", uid=UID, aid="4F4341")
    u = inspect(admin)["applications"][0]
    assert u["problems"] == [] and 4 in u["opens_now"]


QR = "OC1:0000AC276EFB0250:032D77B4DFC66E71339D6775E82021DC80176779D14E3C93AAD0ADA154C166C4E0"


def _lock_taps(card, state=0, site_aid="000000", door=0):
    """What a lock does with an identify card: writes its identity into file 0 (plain)."""
    _, dev, pub = QR.split(":")
    rec = (bytes([1, state]) + bytes.fromhex(dev) + bytes.fromhex(pub) + bytes([0, 3, 0])
           + bytes.fromhex(site_aid)[::-1] + door.to_bytes(2, "little"))
    card.apps["4F4349"]["files"][0][:len(rec)] = rec


def test_identify_card_prepare_read_register(admin, hospital, card):
    html = station(admin, "read")
    assert "Prepare identify card" in html
    html = station(admin, "write-identify", uid=UID)
    assert "Identify card ready" in html and "4F4349" in card.apps
    assert "empty — tap it on a lock first" in station(admin, "read")
    _lock_taps(card)
    html = station(admin, "read")
    assert "0000AC276EFB0250" in html and "FACTORY" in html and "Register this lock" in html
    html = station(admin, "register-lock", site=hospital, qr=QR, label="Bench door")
    assert "Lock Bench door registered" in html and "Register this lock" not in html
    locks = admin.get(f"/t/hospital/s/{hospital}/locks").text
    assert "Bench door" in locks
    # clear it again, and remove it with its own (initial) key
    assert "Identify card ready" in station(admin, "write-identify", uid=UID)
    assert "Application 4F4349 removed" in station(admin, "remove-app", uid=UID, aid="4F4349")


def test_identify_app_on_a_user_card_is_flagged(admin, hospital, card):
    s = person(admin, hospital, "2001")
    station(admin, "write-user", site=hospital, person=s["id"], uid=UID)
    assert "user card" in station(admin, "write-identify", uid=UID)          # refused without the tick
    assert "4F4349" not in card.apps
    station(admin, "write-identify", uid=UID, on_user_card="1")
    html = station(admin, "read")
    assert "opens NO door" in html and "identify application 4F4349" in html
