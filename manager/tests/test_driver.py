"""The structured card-driver interface (modules/reader/driver.py)."""

from fakecard import FakeDesfire

from ocmanager.modules.reader import driver as DR
from ocmanager.protocol import encoder as E
from ocmanager.protocol import holder as H

UID = "04AABBCCDDEE80"


def _all_commands():
    k = "11" * 16
    cmds = [s.cmd for s in E.user_app_steps("4F4331", bytes(16), bytes(8), k, k, k)]
    cmds += [s.cmd for s in E.pin_protect_steps(k, bytes(64))] + [s.cmd for s in E.pin_reset_steps(k)]
    cmds += [s.cmd for s in E.pin_change_steps(k, "22" * 16, bytes(64))] + [s.cmd for s in E.pin_remove_steps(k)]
    cmds += [s.cmd for s in E.identify_card_steps(False)]
    cmds += [E.create_app_step("4F4331", free=True).cmd, E.delete_app_step("4F4331", app_key=k).cmd,
             E.random_uid_step(f"-n 0 -t aes -k {k}").cmd, E.getuid_cmd(f"-n 2 -t aes -k {k}", "4F4331"),
             E.read_cmd("4F4331", 0, 1, k), E.read_cmd(H.INFO_AID, 0), E.lsfiles_cmd("4F4331"),
             "hf 14a info", "hf mfdes info", "hf mfdes getaids --no-auth", f"hf mfdes auth {H.FACTORY_AUTH}"]
    return cmds


def test_every_manager_command_maps_to_an_operation_and_back():
    for c in _all_commands():
        op = DR.parse_cmd(c)
        assert op.name in DR.OPS, c
        again = DR.parse_cmd(DR.to_cmd(op))
        assert again == op, (c, DR.to_cmd(op))


def test_unsupported_commands_are_reported_not_crashing():
    r = DR.DriverReader(DR.Pm3Driver(FakeDesfire(UID).batch))
    out = r.batch(["hw tune", "hf 14a info"])
    assert "not supported" in out[0] and "UID: 04 AA BB" in out[1]


def test_station_writes_through_the_driver(app, admin, hospital):
    card = FakeDesfire(UID)
    app.state.card_reader = DR.DriverReader(DR.Pm3Driver(card.batch))
    s = admin.api("GET", f"/t/hospital/sites/{hospital}/people", params={"q": "2001"}).json()[0]
    h = {"HX-Request": "true", "X-CSRF-Token": admin.token}
    html = admin.c.post("/t/hospital/reader/write-user", data={"site": hospital, "person": s["id"], "uid": UID},
                        headers=h).text
    assert "written and verified (create)" in html and "4F4331" in card.apps
    assert any(c.startswith("hf mfdes createfile") for c in card.log)       # really went through Pm3Driver


class ToyEncoder:
    """What a manufacturer writes: no Proxmark, just the operations it supports."""
    name = "toy-encoder"

    def __init__(self):
        self.seen = []

    def run(self, ops):
        out = []
        for op in ops:
            self.seen.append(op.name)
            if op.name == "card_info":
                out.append(DR.OpResult(True, info={"uid": bytes.fromhex(UID), "atqa": "03 44", "sak": "20",
                                                   "type": "MIFARE DESFire EV3"}))
            elif op.name == "list_apps":
                out.append(DR.OpResult(True, info={"aids": ["123456"]}))
            elif op.name == "chip_info":
                out.append(DR.OpResult(True, info={"free_memory": 4000, "key_type": "AES",
                                                   "rights": [("CMK required for create/delete", "NO")]}))
            else:
                out.append(DR.OpResult(False, error="not implemented in the toy"))
        return out


def test_a_vendor_driver_without_proxmark(app, admin, hospital):
    toy = ToyEncoder()
    app.state.card_reader = DR.DriverReader(toy)
    d = admin.api("POST", "/t/hospital/reader/inspect").json()
    assert d["present"] and d["uid"] == UID and d["aids"] == ["123456"]
    assert {"card_info", "list_apps", "chip_info"} <= set(toy.seen)
