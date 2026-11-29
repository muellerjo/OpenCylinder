"""Card drivers: connect any DESFire encoder to the manager.

The manager's card logic (protocol/encoder.py) speaks in reader commands of
the Proxmark3 dialect and reads the answers with a handful of parsers. A
manufacturer's programming device should not have to imitate that. So the
reader boundary is a small STRUCTURED interface instead:

    class MyEncoder:                          # a plug-in
        name = "acme-encoder"
        def run(self, ops: list[Op]) -> list[OpResult]: ...   # one card session

13 operations with typed parameters (see OPS). The adapter `DriverReader`
translates the manager's commands into `Op`s and renders each `OpResult` back
into what the parsers expect — the card logic does not change.

Register a driver with an entry point and select it with OCM_CARD_DRIVER:

    [project.entry-points."ocmanager.card_drivers"]
    acme-encoder = "acme_ocm:make_driver"        # make_driver(settings) -> driver

`Pm3Driver` below is the reference implementation (the Proxmark3 itself),
and the test suite runs the whole card station through it.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from typing import Protocol

from ...protocol import encoder as E

# name -> what it does (arguments in Op.args; aid / auth on the Op)
OPS = {
    "card_info": "ISO 14443-A data of the card in the field. info: uid (bytes), atqa, sak, ats (hex str), type (str)",
    "chip_info": "DESFire version data (optional). info: product, hw_version, sw_version, storage, free_memory (int), "
                 "key_type, rights (list of (text, YES/NO)), production, batch, signature (str)",
    "list_apps": "application IDs. auth None = without authentication. info: aids (list of 6-hex str)",
    "authenticate": "authenticate (card level when aid is None)",
    "create_app": "create application aid. args: ks1 (int), num_keys (int), key_algo ('aes'|'2tdea'|'3tdea'|'des'). "
                  "auth None = free create (no card master key)",
    "delete_app": "delete application aid. args: app_auth (bool: auth is the application's key 0, not the card's)",
    "change_key": "change key args.key_no (of application aid, or card level). args: old_algo, old_key (bytes), "
                  "new_algo, new_key (bytes), new_version (int | None)",
    "create_file": "standard data file. args: fid, size, comm ('plain'|'mac'|'encrypt'), read, write, read_write, "
                   "change (each 'free' | 'key0'..'key13' | 'deny')",
    "write": "write args.data (bytes) to file args.fid at offset 0. args: comm. auth None = free write",
    "read": "read file args.fid (args.length bytes, None = whole file). args: comm. auth None = free read. data: bytes",
    "list_files": "file list (optional, informational). info: files (list of dicts fid, type, mode, rights, settings)",
    "format": "erase the whole card (card master key in auth)",
    "get_uid": "real 7-byte UID (also of random-UID cards), authenticated. data: bytes",
    "set_config": "SetConfiguration. args: param (int), data (bytes)",
}


@dataclass(frozen=True)
class Auth:
    key_no: int
    algo: str                     # 'aes' | 'des' | '2tdea' | '3tdea'
    key: bytes
    kdf: str | None = None        # 'AN10922' = diversify `key` with kdf_input first
    kdf_input: bytes = b""


@dataclass
class Op:
    name: str
    aid: str | None = None        # 6 hex digits, big endian as written in the spec
    auth: Auth | None = None
    args: dict = field(default_factory=dict)


@dataclass
class OpResult:
    ok: bool
    data: bytes = b""
    info: dict = field(default_factory=dict)
    error: str = ""


class CardDriver(Protocol):
    name: str

    def run(self, ops: list[Op]) -> list[OpResult]:
        """Run the operations in ONE card session, in order. Each op gets its own result;
        a failed op does not stop the following ones (some steps are expected to fail)."""
        ...


class Unsupported(ValueError):
    pass


# ------------------------------------------------------------------ command -> Op

_VALUED = {"-n", "-t", "-k", "--aid", "--ks1", "--ks2", "--dstalgo", "--numkeys", "--newkeyno", "--oldalgo",
           "--oldkey", "--newalgo", "--newkey", "--newver", "--fid", "--size", "--amode", "--rrights", "--wrights",
           "--rwrights", "--chrights", "-m", "-d", "-l", "--param", "--data", "--kdf", "-i", "--keynum"}
_FLAGS = {"--no-auth", "--appauth"}
_NAMES = {"getaids": "list_apps", "auth": "authenticate", "createapp": "create_app", "deleteapp": "delete_app",
          "changekey": "change_key", "createfile": "create_file", "write": "write", "read": "read",
          "lsfiles": "list_files", "formatpicc": "format", "getuid": "get_uid", "setconfig": "set_config",
          "info": "chip_info"}


def _opts(tokens: list[str]) -> dict:
    o: dict = {}
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in _FLAGS:
            o[t] = True
            i += 1
        elif t in _VALUED and i + 1 < len(tokens):
            o[t] = tokens[i + 1]
            i += 2
        else:
            raise Unsupported(f"unknown option {t!r}")
    return o


def _auth(o: dict) -> Auth | None:
    if "--no-auth" in o or "-k" not in o:
        return None
    return Auth(int(o.get("-n", "0")), o.get("-t", "2tdea").lower(), bytes.fromhex(o["-k"]),
                o.get("--kdf"), bytes.fromhex(o.get("-i", "")))


def parse_cmd(cmd: str) -> Op:
    """One manager reader command -> Op (raises Unsupported)."""
    t = shlex.split(cmd)
    if t[:3] == ["hf", "14a", "info"]:
        return Op("card_info")
    if t[:2] != ["hf", "mfdes"] or len(t) < 3 or t[2] not in _NAMES:
        raise Unsupported(f"unsupported command: {cmd.split(' -')[0]}")
    name, o = _NAMES[t[2]], _opts(t[3:])
    aid = o.get("--aid", "").upper() or None
    a: dict = {}
    if name == "create_app":
        a = {"ks1": int(o.get("--ks1", "0F"), 16), "num_keys": int(o.get("--numkeys", "1")),
             "key_algo": o.get("--dstalgo", "des").lower()}
    elif name == "delete_app":
        a = {"app_auth": "--appauth" in o}
    elif name == "change_key":
        a = {"key_no": int(o.get("--newkeyno", "0")), "old_algo": o.get("--oldalgo", "").lower(),
             "old_key": bytes.fromhex(o.get("--oldkey", "")), "new_algo": o.get("--newalgo", "").lower(),
             "new_key": bytes.fromhex(o.get("--newkey", "")),
             "new_version": int(o["--newver"], 16) if "--newver" in o else None}
    elif name == "create_file":
        a = {"fid": int(o.get("--fid", "0"), 16), "size": int(o.get("--size", "0"), 16),
             "comm": o.get("--amode", "plain").lower(), "read": o.get("--rrights", "key0"),
             "write": o.get("--wrights", "key0"), "read_write": o.get("--rwrights", "key0"),
             "change": o.get("--chrights", "key0")}
    elif name in ("write", "read"):
        a = {"fid": int(o.get("--fid", "0"), 16), "comm": o.get("-m", "plain").lower()}
        if name == "write":
            a["data"] = bytes.fromhex(o.get("-d", ""))
        else:
            a["length"] = int(o["-l"], 16) if "-l" in o else None
    elif name == "set_config":
        a = {"param": int(o.get("--param", "0"), 16), "data": bytes.fromhex(o.get("--data", ""))}
    return Op(name, aid, _auth(o), a)


# ------------------------------------------------------------------ OpResult -> what the parsers read

def _hexsp(b: bytes) -> str:
    return b.hex(" ").upper()


def render(op: Op, r: OpResult) -> str:
    if not r.ok:
        return f"[-] {op.name} failed: {r.error or 'error'}"
    i = r.info
    if op.name == "card_info":
        lines = [f"[+]  UID: {_hexsp(i['uid'])}", f"[+] ATQA: {i.get('atqa', '')}", f"[+]  SAK: {i.get('sak', '')}"]
        if i.get("type"):
            lines += ["[+] Possible types:", f"[+]    {i['type']}"]
        if i.get("ats"):
            lines.append(f"[+] ATS: {i['ats']}")
        return "\n".join(lines)
    if op.name == "chip_info":
        lines = [f"[+]      Batch number: {i.get('batch', '')}", f"[+]   Production date: {i.get('production', '')}",
                 f"[+]      Product type: {i.get('product', '')}", "[=] --- Hardware Information",
                 f"[=]        Version: {i.get('hw_version', '')}", f"[=]   Storage size: {i.get('storage', '')}",
                 "[=] --- Software Information", f"[=]        Version: {i.get('sw_version', '')}",
                 "[=] --------- Card capabilities ---------", f"[=] {i.get('capabilities', '')}"]
        if i.get("signature"):
            lines.append(f"[+]        Signature verification: {i['signature']}")
        lines += [f"[+] [....] {t:<42}: {v}" for t, v in i.get("rights", [])]
        if i.get("key_type"):
            lines.append(f"[+] Key type... {i['key_type']}")
        if i.get("free_memory") is not None:
            lines.append(f"[+]    Available free memory on card... {i['free_memory']} bytes")
        return "\n".join(lines)
    if op.name == "list_apps":
        aids = i.get("aids", [])
        return f"[+] --- AID list ( {len(aids)} found )\n[+] " + ", ".join(aids)
    if op.name == "read":
        d = r.data
        rows = [f"[=] {k:3}/0x{k:02X} | {_hexsp(d[k:k + 16]):<47} | {'.' * len(d[k:k + 16])}" for k in range(0, len(d), 16)]
        return f"[+] Read {len(d)} bytes from file 0x{op.args['fid']:02X}\n" + "\n".join(rows)
    if op.name == "list_files":
        return "\n".join(f"[+]  {f['fid']} |      | {f.get('type', '')} | {f.get('mode', '')} | {f.get('rights', '')} | "
                         f"{f.get('settings', '')}" for f in i.get("files", []))
    if op.name == "get_uid":
        return f"[+] Desfire UID[{len(r.data)}]: {_hexsp(r.data)}"
    return f"[+] {op.name} ok"


class DriverReader:
    """The manager's reader on top of a structured CardDriver."""

    def __init__(self, driver: CardDriver):
        self.driver = driver
        self.name = getattr(driver, "name", "card driver")

    def batch(self, cmds: list[str]) -> list[str]:
        ops: list[Op | None] = []
        for c in cmds:
            try:
                ops.append(parse_cmd(c))
            except Unsupported as e:
                ops.append(None)
                _ = e
        runnable = [o for o in ops if o is not None]
        results = iter(self.driver.run(runnable) if runnable else [])
        out = []
        for c, o in zip(cmds, ops):
            out.append(render(o, next(results, OpResult(False, error="no result"))) if o is not None
                       else f"[-] not supported by {self.name}: {c.split(' -')[0]}")
        return out


# ------------------------------------------------------------------ reference driver: the Proxmark3

def to_cmd(op: Op) -> str:
    """Op -> Proxmark3 command (the inverse of parse_cmd)."""
    def auth(a: Auth | None) -> str:
        if a is None:
            return " --no-auth"
        s = f" -n {a.key_no} -t {a.algo} -k {a.key.hex().upper()}"
        return s + (f" --kdf {a.kdf} -i {a.kdf_input.hex().upper()}" if a.kdf else "")
    aid = f" --aid {op.aid}" if op.aid else ""
    a = op.args
    if op.name == "card_info":
        return "hf 14a info"
    if op.name == "chip_info":
        return "hf mfdes info"
    if op.name == "list_apps":
        return "hf mfdes getaids" + (" --no-auth" if op.auth is None else auth(op.auth))
    if op.name == "authenticate":
        return f"hf mfdes auth{aid}{auth(op.auth)}"
    if op.name == "create_app":
        return (f"hf mfdes createapp{aid} --ks1 {a['ks1']:02X} --dstalgo {a['key_algo']} --numkeys {a['num_keys']}"
                + auth(op.auth))
    if op.name == "delete_app":
        return f"hf mfdes deleteapp{aid}" + (" --appauth" if a.get("app_auth") else "") + (auth(op.auth) if op.auth else "")
    if op.name == "change_key":
        s = (f"hf mfdes changekey{aid}{auth(op.auth)} --newkeyno {a['key_no']} --oldalgo {a['old_algo']} "
             f"--oldkey {a['old_key'].hex().upper()} --newalgo {a['new_algo']} --newkey {a['new_key'].hex().upper()}")
        return s + (f" --newver {a['new_version']:02X}" if a.get("new_version") is not None else "")
    if op.name == "create_file":
        return (f"hf mfdes createfile{aid}{auth(op.auth)} --fid {a['fid']:02X} --size {a['size']:06X} "
                f"--amode {a['comm']} --rrights {a['read']} --wrights {a['write']} --rwrights {a['read_write']} "
                f"--chrights {a['change']}")
    if op.name == "write":
        return f"hf mfdes write{aid}{auth(op.auth)} -m {a['comm']} --fid {a['fid']:02X} -d {a['data'].hex().upper()}"
    if op.name == "read":
        mode = f" -m {a['comm']}" if op.auth is not None else ""
        return (f"hf mfdes read{aid}{auth(op.auth)}{mode} --fid {a['fid']:02X}"
                + (f" -l {a['length']:06X}" if a.get("length") else ""))
    if op.name == "list_files":
        return f"hf mfdes lsfiles{aid} --no-auth"
    if op.name == "format":
        return "hf mfdes formatpicc" + (auth(op.auth) if op.auth else "")
    if op.name == "get_uid":
        return f"hf mfdes getuid{aid}{auth(op.auth)}"
    if op.name == "set_config":
        return f"hf mfdes setconfig{auth(op.auth)} --param {a['param']:02X} --data {a['data'].hex().upper()}"
    raise Unsupported(op.name)


def from_output(op: Op, out: str) -> OpResult:
    """Proxmark3 output -> OpResult."""
    if E.looks_failed(out):
        return OpResult(False, error=next((ln[4:].strip() for ln in out.splitlines() if ln.startswith(("[-]", "[!"))),
                                          "error"))
    if op.name == "card_info":
        d = E.parse_14a(out)
        uid, _rnd = E.read_uid(out)
        if not uid:
            return OpResult(False, error="no card")
        return OpResult(True, info={"uid": bytes.fromhex(uid), "atqa": d.get("atqa") or "", "sak": d.get("sak") or "",
                                    "ats": d.get("ats") or "", "type": (d.get("types") or [""])[0]})
    if op.name == "chip_info":
        d = E.parse_mfdes_info(out)
        return OpResult(True, info={"product": d.get("product"), "hw_version": d.get("hw_version"),
                                    "sw_version": d.get("sw_version"), "storage": d.get("hw_storage"),
                                    "free_memory": d.get("free_memory"), "key_type": d.get("picc_key_type"),
                                    "rights": d.get("picc_rights") or [], "production": d.get("production"),
                                    "batch": d.get("batch"), "signature": d.get("originality"),
                                    "capabilities": d.get("capabilities")})
    if op.name == "list_apps":
        return OpResult(True, info={"aids": E.parse_aids(out)})
    if op.name == "read":
        return OpResult(True, data=bytes.fromhex(E.data_hex(out)))
    if op.name == "list_files":
        return OpResult(True, info={"files": E.parse_lsfiles(out)})
    if op.name == "get_uid":
        u = E.parse_real_uid(out)
        return OpResult(bool(u), data=bytes.fromhex(u) if u else b"", error="" if u else "no UID")
    return OpResult(True)


class Pm3Driver:
    """Reference CardDriver: a Proxmark3 (Iceman client). `batch` runs Proxmark commands in one session."""

    name = "proxmark3"

    def __init__(self, batch):
        self._batch = batch

    def run(self, ops: list[Op]) -> list[OpResult]:
        outs = self._batch([to_cmd(o) for o in ops])
        return [from_output(o, out) for o, out in zip(ops, outs)]


def load_driver(name: str, settings):
    """A card driver registered under the entry point group 'ocmanager.card_drivers'."""
    from importlib.metadata import entry_points
    for ep in entry_points(group="ocmanager.card_drivers"):
        if ep.name == name:
            return ep.load()(settings)
    raise RuntimeError(f"card driver {name!r} is not installed (entry point group 'ocmanager.card_drivers')")
