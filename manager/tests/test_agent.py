"""Encoder agent: the card station on the server, the Proxmark3 at the operator's PC."""

import threading
import time

from conftest import Browser, make_user
from fakecard import FakeDesfire

from ocmanager.modules.reader import agent as A

UID = "04AABBCCDDEE80"


def _token(b) -> str:
    import re
    r = b.post("/account/tokens", {"name": "encoder PC", "days": "30"})
    tok = re.search(r"(ocm_[A-Za-z0-9_\-]+)", r.text).group(1)
    assert re.search(rf"manager/agent.py --server http://\S+ --token {tok}", r.text)      # ready to copy
    return tok


def test_allowed_commands():
    assert A.allowed("hf 14a info") and A.allowed("hf mfdes getaids --no-auth")
    for bad in ("hw tune", "script run x", "hf mfdes info; hw reset", "!rm -rf /", "lf search", "hf mfdes info\nhw"):
        assert not A.allowed(bad), bad


def test_station_works_through_the_agent(app, hospital):
    app.state.card_reader = None                       # no local reader on the "server"
    app.state.settings.pm3_path = None
    make_user(app, "eva", admin=True)
    eva = Browser(app).login("eva")
    eva.post("/platform/tenants/1/members", {"username": "eva", "role": "owner"})
    html = eva.get("/t/hospital/reader").text
    assert "no reader" in html
    token = _token(eva)
    assert "not connected" in eva.get("/account").text

    # the agent (normally on the encoder PC): long-poll via the API with the token, the fake card as "Proxmark3"
    card = FakeDesfire(UID)
    stop = threading.Event()

    def agent_loop():
        hdr = {"Authorization": f"Bearer {token}"}
        while not stop.is_set():
            r = eva.c.get("/api/v1/agent/next", params={"name": "desk-pc"}, headers=hdr)
            job = r.json()
            if job:
                eva.c.post(f"/api/v1/agent/result/{job['id']}", json={"outs": card.batch(job["cmds"])}, headers=hdr)

    import ocmanager.modules.reader.agent as mod
    mod.POLL_SECONDS = 0.3
    t = threading.Thread(target=agent_loop, daemon=True)
    t.start()
    try:
        for _ in range(50):
            if "connected · desk-pc" in eva.get("/account").text:
                break
            time.sleep(0.05)
        html = eva.c.post("/t/hospital/reader/read", headers={"HX-Request": "true", "X-CSRF-Token": eva.token}).text
        assert "Proxmark3 · desk-pc" in html and UID in html
        # another operator has no agent: no reader for them
        assert "no reader" in hospital_admin_page(app)
    finally:
        stop.set()
        t.join(2)


def hospital_admin_page(app):
    b = Browser(app).login("alice")
    return b.get("/t/hospital/reader").text


def test_agent_needs_a_token_not_a_session(admin):
    assert admin.c.get("/api/v1/agent/next").status_code == 401


def test_job_times_out_without_agent():
    b = A.Broker()
    t0 = time.monotonic()
    try:
        b.submit(7, ["hf 14a info"], timeout=0.2)
        raise AssertionError("should time out")
    except A.AgentError as e:
        assert "did not answer" in str(e)
    assert time.monotonic() - t0 < 2 and not b.online(7)
