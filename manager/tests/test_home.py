"""Start page, logo link, favicon."""

from fakecard import FakeDesfire


def test_logo_leads_to_the_start_page(admin, hospital):
    r = admin.get("/", follow_redirects=False)
    assert r.headers["location"] == "/t/hospital"
    html = admin.get("/t/hospital").text
    assert 'class="brand" href="/"' in html and "/static/favicon.svg" in html
    assert "Card station" in html and "Needs attention" in html and "St. Example Hospital" in html
    assert "uses the public dev test keys" in html
    assert "people need a card" in html                           # nobody's card is written yet
    assert admin.get("/static/favicon.svg").text.startswith("<svg")
    assert "New site" in admin.get("/t/hospital/sites").text      # sites list moved here


def test_start_page_tracks_locks_and_maintenance(app, admin, hospital):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    app.state.card_reader = FakeDesfire()
    api = f"/t/hospital/sites/{hospital}"
    pub = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.CompressedPoint).hex().upper()
    lk = admin.api("POST", api + "/locks", json={"qr": f"OC1:00000000000000AC:{pub}", "label": "Ward door"}).json()
    admin.api("POST", api + f"/cards/lock/{lk['id']}", json={"kind": "commissioning", "door": 4})
    html = admin.get("/t/hospital").text
    assert "Lock Ward door" in html and "tap it on the lock, then confirm" in html
    admin.api("POST", api + f"/locks/{lk['id']}/confirm")
    # a blacklist change after the last maintenance card -> the locks are behind
    sara = admin.api("GET", api + "/people", params={"q": "2001"}).json()[0]
    admin.api("PUT", api + f"/credentials/{sara['credentials'][0]['id']}/status", json={"status": "blacklisted"})
    html = admin.get("/t/hospital").text
    assert "don&#39;t know the latest" in html and "kind=maintenance" in html
    # write a maintenance card -> the hint is gone
    admin.c.post("/t/hospital/reader/write-admin", data={"site": hospital, "uid": "04AABBCCDDEE80",
                                                          "kind": "maintenance", "valid_days": "2"},
                 headers={"HX-Request": "true", "X-CSRF-Token": admin.token})
    assert "don&#39;t know the latest" not in admin.get("/t/hospital").text


def test_auditor_start_page_has_no_write_hints(app, admin, hospital):
    from conftest import Browser, make_user
    make_user(app, "aud")
    admin.post("/t/hospital/members", {"username": "aud", "role": "auditor"})
    html = Browser(app).login("aud").get("/t/hospital").text
    assert "Needs attention" in html and "need a card —" not in html


def test_activity_hides_card_reads(app, admin, hospital):
    app.state.card_reader = FakeDesfire()
    for _ in range(10):
        admin.api("POST", "/t/hospital/reader/inspect")
    html = admin.get("/t/hospital").text
    assert "read card" not in html and "imported the site from site.json" in html


def test_activity_reads_like_sentences(app, admin, hospital):
    from fakecard import FakeDesfire
    card = FakeDesfire()
    app.state.card_reader = card
    api = f"/t/hospital/sites/{hospital}"
    H = {"HX-Request": "true", "X-CSRF-Token": admin.token}
    sara = admin.api("GET", api + "/people", params={"q": "2001"}).json()[0]
    admin.c.post("/t/hospital/reader/write-user", data={"site": hospital, "person": sara["id"], "uid": card.uid}, headers=H)
    admin.api("PUT", api + f"/credentials/{sara['credentials'][0]['id']}/status",
              json={"status": "blacklisted", "note": "lost on the bus"})
    admin.c.post("/t/hospital/reader/write-admin", data={"site": hospital, "uid": card.uid, "kind": "maintenance",
                                                          "valid_days": "2", "on_user_card": "1"}, headers=H)
    admin.c.post("/t/hospital/reader/remove-app", data={"uid": card.uid, "aid": "4F4341"}, headers=H)
    html = admin.get("/t/hospital").text
    assert "wrote a user card — Sara Yilmaz — credential 2001, 3 entries onto card 04AABBCCDDEE80" in html
    assert "blacklisted card 2001 of Sara Yilmaz — lost on the bus" in html
    assert "wrote a maintenance card — 2 blacklist entries" in html
    assert "removed application 4F4341 from card 04AABBCCDDEE80" in html
    assert "prepared a user card" not in html                     # shown once, as "wrote …"
    audit = admin.get("/t/hospital/audit").text
    assert "What happened" in audit and "prepared a user card" in audit and "card.written" in audit   # raw in details


def test_audit_hides_reads_unless_asked(app, admin, hospital):
    from fakecard import FakeDesfire
    app.state.card_reader = FakeDesfire()
    admin.api("POST", "/t/hospital/reader/inspect")
    assert "read card" not in admin.get("/t/hospital/audit").text
    assert "read card 04AABBCCDDEE80" in admin.get("/t/hospital/audit?reads=1").text
