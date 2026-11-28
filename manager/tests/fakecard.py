"""A simulated Proxmark3 + DESFire card, good enough to test reading AND writing.

Understands the commands the manager sends (hf 14a info, getaids, formatpicc,
createapp, deleteapp, changekey, createfile, write, read) and enforces the
access rights OpenCylinder sets: write with key 0 only, read with key 1 (or
key 0), UID key 2 cannot read, free-read files readable without auth.
"""

import re

ZERO = "00" * 16


def dump(data: bytes) -> str:
    lines = [f"[+] Read {len(data)} bytes from file 0x00 offset 0",
             "[=]  Offset  | Data                                            | Ascii",
             "[=] ----------------------------------------------------------------------------"]
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        lines.append(f"[=] {i:3}/0x{i:02X} | {chunk.hex(' ').upper():<47} | {'.' * len(chunk)}")
    return "\n".join(lines)


def arg(cmd, name):
    m = re.search(rf"--{name} (\S+)", cmd)
    return m.group(1) if m else None


class FakeDesfire:
    def __init__(self, uid="04AABBCCDDEE80"):
        self.uid = uid
        self.present = True
        self.apps: dict[str, dict] = {}
        self.log: list[str] = []
        self.dam = {0x10: ZERO, 0x11: ZERO, 0x12: ZERO}     # raw DAM keys (factory: not usable)
        self.dam_stored = dict(self.dam)                     # as the card reports them (parity bits)
        self.slots: dict[int, str] = {}

    # what the manager calls
    def batch(self, cmds):
        return [self.run(c) for c in cmds]

    def run(self, c):
        self.log.append(c)
        if not self.present:
            return "[-] iso14443a card select failed"
        if c == "hf 14a info":
            return f"[+]  UID: {bytes.fromhex(self.uid).hex(' ').upper()} \n[+] MIFARE DESFire EV3 8K"
        if c == "hf mfdes getaids":
            return f"[+] --- AID list ( {len(self.apps)} found )\n[+] " + " ".join(self.apps)
        if c == "hf mfdes info":
            used = sum(len(f) for a in self.apps.values() for f in a["files"].values())
            return ("[+]      Batch number: 21 37 52 30 30\n[+]   Production date: week 34 / 2025\n"
                    "[=] --- Hardware Information\n[=]    raw: 04010133001A05\n[=]        Version: 33.0 ( DESFire EV3 )\n"
                    "[=]   Storage size: 0x1A ( 8192 bytes )\n[=] --- Software Information\n[=]        Version: 3.0\n"
                    "[=] ----- Card capabilities -----\n[=] \t3.0 - DESFire Ev3\n"
                    "[+]        Signature verification: successful\n"
                    "[+] [1...] CMK Configuration changeable               : YES\n[+] Key type... 2TDEA\n"
                    f"[+]    Available free memory on card... {7000 - used} bytes")
        if c.startswith("hf mfdes lsfiles"):
            app = self.apps.get(arg(c, "aid"))
            if app is None:
                return "[!] Select application error"
            rows = [f"[+]  {fid:02X} |      | 0x00 Standard data   | {'Plain' if fid in app['free'] else 'Full'}  | "
                    f"1000, key1 key0 key0 key0 | Size {len(f)} / 0x{len(f):X}" for fid, f in app["files"].items()]
            return "[=] --- File list ---\n[+]  ID |ISO ID| File type | Mode | Rights | File settings\n" + "\n".join(rows)
        if c == "hf mfdes formatpicc":                                  # DAM keys survive a format
            self.apps.clear()
            self.slots.clear()
            return "[+] Desfire format: done!"
        aid = arg(c, "aid")
        if c.startswith("hf mfdes changekey") and aid is None:            # card level: DAM keys
            from ocmanager.protocol.dam import stored_2tdea
            no, old, new = int(arg(c, "newkeyno")), arg(c, "oldkey"), arg(c, "newkey")
            if no not in self.dam or old != self.dam_stored[no]:
                return "[!] Change key error: authentication / old key wrong"
            self.dam[no], self.dam_stored[no] = new, stored_2tdea(new)
            return "[+] Change key ok"
        if c.startswith("hf mfdes createdelegateapp"):
            from ocmanager.protocol import dam as D
            if self.dam[0x10] == ZERO or re.search(r"-k (\w+)", c).group(1) != self.dam[0x10]:
                return "[!] DAM authentication error"
            slot, quota = int(arg(c, "damslot"), 16), int(arg(c, "quota"), 16)
            p1 = D.part1(bytes.fromhex(aid)[::-1], slot, int(arg(c, "damslotver"), 16), quota,
                         int(arg(c, "ks1"), 16), int(arg(c, "ks2"), 16))
            mac = D.dammac(bytes.fromhex(self.dam[0x11]), p1, bytes.fromhex(arg(c, "enck")))
            if mac.hex().upper() != arg(c, "dammac").upper():
                return "[!] CreateDelegatedApplication error: DAMMAC wrong (grant not from this card owner)"
            if slot in self.slots or aid in self.apps:
                return "[!] CreateDelegatedApplication error: duplicate"
            self.slots[slot] = aid
            self.apps[aid] = {"keys": {0: ZERO, 1: ZERO, 2: ZERO}, "files": {}, "free": set()}
            return "[+] Delegated application created"
        key = re.search(r"-k (\w+)", c)
        key = key.group(1) if key else None
        if c.startswith("hf mfdes createapp"):
            if aid in self.apps:
                return "[!] Desfire CreateApplication command error. Result: -20 Duplicate"
            self.apps[aid] = {"keys": {0: ZERO, 1: ZERO, 2: ZERO}, "files": {}, "free": set()}
            return "[+] Desfire application 000000 successfully created"
        if c.startswith("hf mfdes deleteapp"):
            if aid not in self.apps:
                return "[!] Desfire DeleteApplication command error. Result: -20 not found"
            del self.apps[aid]
            return "[+] Desfire application deleted"
        app = self.apps.get(aid)
        if app is None:
            return "[!] Select application error. Result: -20 not found"
        keyno = int(re.search(r"-n (\d+)", c).group(1)) if " -n " in c else None
        authed = keyno is not None and app["keys"].get(keyno) == key
        if keyno is not None and not authed:
            return "[!] Authentication error"
        if c.startswith("hf mfdes changekey"):
            if keyno != 0:
                return "[!] changekey error: denied"
            app["keys"][int(arg(c, "newkeyno"))] = arg(c, "newkey")
            return "[+] Change key ok"
        fid = int(arg(c, "fid"), 16) if arg(c, "fid") else None
        if c.startswith("hf mfdes createfile"):
            if keyno != 0:
                return "[!] createfile error: denied"
            app["files"][fid] = bytearray(int(arg(c, "size"), 16))
            if "--rrights free" in c:
                app["free"].add(fid)
            return "[+] File created"
        if c.startswith("hf mfdes write"):
            if keyno != 0:
                return "[!] Write data file error: denied"
            data = bytes.fromhex(arg(c, "d") or re.search(r"-d (\w+)", c).group(1))
            f = app["files"][fid]
            f[:len(data)] = data
            return f"[=] Write data file {fid:02X} success"
        if c.startswith("hf mfdes read"):
            free = "--no-auth" in c and fid in app["free"]
            if not free and keyno not in (0, 1):
                return "[!] Read data file error: denied"
            f = bytes(app["files"][fid])
            ln = arg(c, "l")
            return dump(f[:int(ln, 16)] if ln else f)
        return "[!] unknown command"
