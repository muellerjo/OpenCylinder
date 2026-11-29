"""Proxmark3 (Iceman client) command plans for the dev encoder.

A plan is a list of Steps. It can be shown (copy into the pm3 client), or run
by the local Proxmark3 driver (ocmanager.modules.encoder). Same commands as
examples/hospital/write_*.py. Dev cards only: factory-default card master key.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass

from .an10922 import diversify
from .bundle import BUNDLE_FILE_SIZE, COMMISSIONING_FILE_SIZE
from .commissioning import AID as COMMISSIONING_AID

ZERO = "00" * 16
RIGHTS = "--amode encrypt --rrights key1 --wrights key0 --rwrights key0 --chrights key0"


@dataclass
class Step:
    desc: str
    cmd: str
    expect: str = "ok"          # ok | fail | any
    verify: str | None = None   # hex that must appear in the output

    def as_dict(self):
        return asdict(self)

    def __getitem__(self, key):            # scripts use step["cmd"], step["expect"], ...
        return getattr(self, key)


def _chkey(aid: str, no: int, new: str) -> str:
    return (f"hf mfdes changekey --aid {aid} -n 0 -t aes -k {ZERO} --newkeyno {no} "
            f"--oldalgo aes --oldkey {ZERO} --newalgo aes --newkey {new} --newver 01")


def user_app_steps(aid: str, file0: bytes, file1_used: bytes, k0: str, k1: str, k2: str,
                   locked_card: bool = False) -> list[Step]:
    """Keys, files, records and checks inside a freshly created site application.
    k0/k1 = this card's diversified issuer/read key, k2 = site UID key (hex).
    locked_card: list applications with --no-auth (a plain getaids authenticates with the
    factory card master key, which a locked card refuses)."""
    a0, a1, a2 = (f"-n {n} -t aes -k {k}" for n, k in ((0, k0), (1, k1), (2, k2)))
    s = [
        Step("A3  set key 1 (site read key, diversified)", _chkey(aid, 1, k1)),
        Step("A3  set key 2 (UID key, site-wide)", _chkey(aid, 2, k2)),
        Step("A3  set key 0 (issuer key, diversified) — last", _chkey(aid, 0, k0)),
        Step(f"A4  application list contains {aid}",
             "hf mfdes getaids --no-auth" if locked_card else "hf mfdes getaids", verify=aid),
        Step("B1  create file 0 (header, 16 bytes)",
             f"hf mfdes createfile --aid {aid} {a0} --fid 00 --size 000010 {RIGHTS}"),
        Step("B1  create file 1 (access list, 128 bytes)",
             f"hf mfdes createfile --aid {aid} {a0} --fid 01 --size 000080 {RIGHTS}"),
        Step("B2  write header with issuer key",
             f"hf mfdes write --aid {aid} {a0} -m encrypt --fid 00 -d {file0.hex().upper()}"),
    ]
    if file1_used:
        s.append(Step("B2  write access list with issuer key",
                      f"hf mfdes write --aid {aid} {a0} -m encrypt --fid 01 -d {file1_used.hex().upper()}"))
    s.append(Step("C1  read header with READ key (like a lock)",
                  f"hf mfdes read --aid {aid} {a1} -m encrypt --fid 00", verify=file0.hex().upper()))
    if file1_used:
        s.append(Step("C1  read access list with READ key",
                      f"hf mfdes read --aid {aid} {a1} -m encrypt --fid 01 -l {len(file1_used):06X}",
                      verify=file1_used.hex().upper()))
    s += [
        Step("C2  write with READ key must be REFUSED (key separation)",
             f"hf mfdes write --aid {aid} {a1} -m encrypt --fid 00 -d {'00' * 16}", expect="fail"),
        Step("C3  read with UID key must be REFUSED (no file rights)",
             f"hf mfdes read --aid {aid} {a2} -m encrypt --fid 00", expect="fail"),
    ]
    return s


def format_and_create_steps(aid: str) -> list[Step]:
    return [
        Step("A1  format card (delete all applications)", "hf mfdes formatpicc"),
        Step(f"A2  create application {aid} with 3 AES keys",
             f"hf mfdes createapp --aid {aid} --ks1 0B --dstalgo aes --numkeys 3"),
    ]


def dam_create_step(aid: str, slot: int, grant: dict) -> Step:
    """EV2/EV3: create the site application DELEGATED in a DAM slot with the card owner's
    grant (EncK, DAMMAC) — no format, other sites' applications stay."""
    quota = int(grant["quota_blocks"])
    return Step(f"A2  create DELEGATED application {aid} (DAM slot {slot}, quota {quota} "
                "blocks) with the owner's grant",
                f"hf mfdes createdelegateapp --aid {aid} --damslot {slot:04X} --damslotver 00 "
                f"--quota {quota:04X} --ks1 {grant['ks1']} --ks2 {grant['ks2']} -t 2TDEA "
                f"-k {grant['dam_auth_key']} --enck {grant['enck']} --dammac {grant['dammac']}")


def dam_key_steps(keys: dict[int, str], old: dict[int, str] | None = None, picc_auth: str = "") -> list[Step]:
    """Card owner: set the DAM keys (0x10 auth, 0x11 MAC, 0x12 ENC, 2TDEA) — authenticated with the
    card master key (factory by default). `old` = the keys' current (stored) values when already set."""
    names = {0x10: "DAM auth key", 0x11: "DAM MAC key", 0x12: "DAM ENC key"}
    auth = picc_auth or f"-n 0 -t 2tdea -k {ZERO}"
    return [Step(f"set {names[no]} (0x{no:02X})",
                 f"hf mfdes changekey {auth} --newkeyno {no} --oldalgo 2tdea "
                 f"--oldkey {(old or {}).get(no, ZERO)} --newalgo 2tdea --newkey {k} --newver 00")
            for no, k in sorted(keys.items())]


def kdf_check_steps(aid: str, read_master_hex: str, kdf_input_hex: str) -> list[Step]:
    """Bench self-check against the Proxmark's own AN10922. Puts the MASTER read key on the
    command line — dev keys only, never for a real site (the manager leaves it out)."""
    return [
        Step("D1  Proxmark's own AN10922 (master read key + --kdf) authenticates",
             f"hf mfdes auth --aid {aid} -n 1 -t aes -k {read_master_hex} --kdf AN10922 -i {kdf_input_hex}"),
        Step("D2  undiversified master read key must be REFUSED",
             f"hf mfdes auth --aid {aid} -n 1 -t aes -k {read_master_hex}", expect="fail"),
    ]


def _auth(picc_auth: str) -> str:
    return f" {picc_auth}" if picc_auth else ""


def create_app_step(aid: str, picc_auth: str = "", free: bool = False) -> Step:
    """Create the site application WITHOUT formatting — other applications stay.
    free: no card master key needed (free create, holder-owned cards — the default).
    picc_auth: card master key auth for cards that require it."""
    tail = " --no-auth" if free else _auth(picc_auth)
    return Step(f"A2  create application {aid} with 3 AES keys",
                f"hf mfdes createapp --aid {aid} --ks1 0B --dstalgo aes --numkeys 3{tail}")


def user_update_steps(aid: str, file0: bytes, file1_full: bytes, k0: str, k1: str) -> list[Step]:
    """Rewrite the record of an existing site application (keys and files stay).
    file1_full = the whole access-list file, unused entries zero (spec)."""
    a0, a1 = f"-n 0 -t aes -k {k0}", f"-n 1 -t aes -k {k1}"
    return [
        Step("B2  write header with issuer key",
             f"hf mfdes write --aid {aid} {a0} -m encrypt --fid 00 -d {file0.hex().upper()}"),
        Step("B2  write access list with issuer key",
             f"hf mfdes write --aid {aid} {a0} -m encrypt --fid 01 -d {file1_full.hex().upper()}"),
        Step("C1  read header with READ key (like a lock)",
             f"hf mfdes read --aid {aid} {a1} -m encrypt --fid 00", verify=file0.hex().upper()),
        Step("C1  read access list with READ key",
             f"hf mfdes read --aid {aid} {a1} -m encrypt --fid 01", verify=file1_full.hex().upper()),
    ]


def delete_app_step(aid: str, picc_auth: str = "", app_key: str | None = None) -> Step:
    """app_key: delete with the application's OWN master key (each organisation deletes only its
    own application). Needs the local Proxmark3 client patch `deleteapp --appauth`."""
    if app_key:
        return Step(f"delete application {aid} (with its own key)",
                    f"hf mfdes deleteapp --aid {aid} --appauth -n 0 -t aes -k {app_key}")
    return Step(f"delete application {aid}", f"hf mfdes deleteapp --aid {aid}{_auth(picc_auth)}")


# ------------------------------------------------------------ holder PIN (protocol/holder.py)

def pin_protect_steps(card_key: str, info: bytes) -> list[Step]:
    """Open card -> PIN card: the info application (salt, free read) and the card master key."""
    from .holder import FACTORY_AUTH, INFO_AID, INFO_SIZE
    z = "00" * 16
    a0 = f"-n 0 -t aes -k {z}"
    return [
        Step("P1  create the OpenCylinder info application (free read)",
             f"hf mfdes createapp --aid {INFO_AID} --ks1 0B --dstalgo aes --numkeys 1 --no-auth"),
        Step("P1  create its file (salt, plain, free read)",
             f"hf mfdes createfile --aid {INFO_AID} {a0} --fid 00 --size {INFO_SIZE:06X} --amode plain "
             "--rrights free --wrights key0 --rwrights key0 --chrights key0"),
        Step("P2  write salt + parameters", f"hf mfdes write --aid {INFO_AID} {a0} -m plain --fid 00 -d {info.hex().upper()}"),
        Step("P3  protect the info application with the card key",
             f"hf mfdes changekey --aid {INFO_AID} {a0} --newkeyno 0 --oldalgo aes --oldkey {z} "
             f"--newalgo aes --newkey {card_key} --newver 01"),
        Step("P4  card master key := key derived from the PIN",
             f"hf mfdes changekey {FACTORY_AUTH} --newkeyno 0 --oldalgo 2tdea --oldkey {z} "
             f"--newalgo aes --newkey {card_key} --newver 01"),
        Step("P5  the factory key no longer works (expected to FAIL)", f"hf mfdes auth {FACTORY_AUTH}", expect="fail"),
    ]


def _to_factory(card_key: str) -> Step:
    """Card master key back to the factory key — as plain DES WITHOUT key version (a 2TDEA key with
    version bits breaks every later encrypted card command: bench finding 2026-11-28)."""
    from .holder import ZERO_DES
    return Step("card master key back to the factory key",
                f"hf mfdes changekey -n 0 -t aes -k {card_key} --newkeyno 0 --oldalgo aes --oldkey {card_key} "
                f"--newalgo des --newkey {ZERO_DES}")


def pin_remove_steps(card_key: str) -> list[Step]:
    """PIN card -> open card; all applications stay."""
    from .holder import INFO_AID
    return [delete_app_step(INFO_AID, app_key=card_key), _to_factory(card_key)]


def pin_reset_steps(card_key: str) -> list[Step]:
    """PIN card -> empty factory card (all applications deleted)."""
    return [Step("erase the card (all applications)", f"hf mfdes formatpicc -n 0 -t aes -k {card_key}"),
            _to_factory(card_key)]


def pin_change_steps(old_key: str, new_key: str, info: bytes) -> list[Step]:
    from .holder import INFO_AID
    return [
        Step("write the new salt", f"hf mfdes write --aid {INFO_AID} -n 0 -t aes -k {old_key} -m plain --fid 00 "
                                   f"-d {info.hex().upper()}"),
        Step("info application key := new card key",
             f"hf mfdes changekey --aid {INFO_AID} -n 0 -t aes -k {old_key} --newkeyno 0 --oldalgo aes "
             f"--oldkey {old_key} --newalgo aes --newkey {new_key} --newver 01"),
        Step("card master key := new card key",
             f"hf mfdes changekey -n 0 -t aes -k {old_key} --newkeyno 0 --oldalgo aes --oldkey {old_key} "
             f"--newalgo aes --newkey {new_key} --newver 01"),
    ]


def identify_card_steps(app_exists: bool) -> list[Step]:
    """Identify card (spec/admin-card.md §5.5): one 64-byte file the LOCK writes its public
    identity into (plain, free read/write — nothing secret). Never opens a door."""
    from .inspect import IDENTIFY_AID as aid
    z = "00" * 16
    s = [] if app_exists else [
        Step(f"create identify application {aid}",
             f"hf mfdes createapp --aid {aid} --ks1 0B --dstalgo aes --numkeys 1 --no-auth"),
        Step("create file 0 (64 bytes, plain, free read / write)",
             f"hf mfdes createfile --aid {aid} -n 0 -t aes -k {z} --fid 00 --size 000040 --amode plain "
             "--rrights free --wrights free --rwrights free --chrights key0"),
    ]
    return s + [Step("clear the identity file", f"hf mfdes write --aid {aid} --fid 00 --no-auth -d {'00' * 64}")]


def format_step(picc_auth: str = "") -> Step:
    return Step("format card (delete ALL applications)", f"hf mfdes formatpicc{_auth(picc_auth)}")


def card_keys(uid: bytes, aid: str, master0: bytes, master1: bytes) -> tuple[str, str]:
    """Per-card keys 0 and 1 (hex) — AN10922 with M = UID || AID (wire order)."""
    m = uid + bytes.fromhex(aid)[::-1]
    return diversify(master0, m).hex().upper(), diversify(master1, m).hex().upper()


def user_card_plan(aid: str, uid: bytes, file0: bytes, file1_used: bytes,
                   issuer_master: bytes, read_master: bytes, uid_key: bytes) -> list[Step]:
    """Format the card, create the site application, write + verify."""
    k0, k1 = card_keys(uid, aid, issuer_master, read_master)
    return format_and_create_steps(aid) + user_app_steps(aid, file0, file1_used, k0, k1, uid_key.hex().upper())


def admin_card_plan(admin_aid: str, uid: bytes, header: bytes, bundle: bytes,
                    admin_issuer_master: bytes, admin_read_master: bytes,
                    app_exists: bool = False, picc_auth: str = "", free: bool = False) -> list[Step]:
    """Admin application next to any user application (write_admin_card.py)."""
    if len(bundle) > BUNDLE_FILE_SIZE:
        raise ValueError(f"bundle too large: {len(bundle)} > {BUNDLE_FILE_SIZE} bytes")
    k0, k1 = card_keys(uid, admin_aid, admin_issuer_master, admin_read_master)
    a0, a1 = f"-n 0 -t aes -k {k0}", f"-n 1 -t aes -k {k1}"
    create = [
        Step(f"A1  delete old admin application {admin_aid} (may not exist)",
             (f"hf mfdes deleteapp --aid {admin_aid} --appauth -n 0 -t aes -k {k0}" if free else
              f"hf mfdes deleteapp --aid {admin_aid}{_auth(picc_auth)}"), expect="any"),
        Step(f"A2  create admin application {admin_aid} with 2 AES keys",
             f"hf mfdes createapp --aid {admin_aid} --ks1 0B --dstalgo aes --numkeys 2"
             + (" --no-auth" if free else _auth(picc_auth))),
        Step("A3  set key 1 (admin read key, diversified)", _chkey(admin_aid, 1, k1)),
        Step("A3  set key 0 (admin issuer key, diversified) — last", _chkey(admin_aid, 0, k0)),
        Step("B1  create file 0 (admin header, 16 bytes)",
             f"hf mfdes createfile --aid {admin_aid} {a0} --fid 00 --size 000010 {RIGHTS}"),
        Step(f"B1  create file 1 (bundle, {BUNDLE_FILE_SIZE} bytes)",
             f"hf mfdes createfile --aid {admin_aid} {a0} --fid 01 --size {BUNDLE_FILE_SIZE:06X} {RIGHTS}"),
    ]
    return ([] if app_exists else create) + [
        Step("B2  write admin header",
             f"hf mfdes write --aid {admin_aid} {a0} -m encrypt --fid 00 -d {header.hex().upper()}"),
        Step("B2  write signed bundle",
             f"hf mfdes write --aid {admin_aid} {a0} -m encrypt --fid 01 -d {bundle.hex().upper()}"),
        Step("C1  read bundle back with admin READ key",
             f"hf mfdes read --aid {admin_aid} {a1} -m encrypt --fid 01 -l {len(bundle):06X}",
             verify=bundle.hex().upper()),
    ]


def commissioning_card_plan(bundle: bytes, app_exists: bool = False, picc_auth: str = "",
                            free: bool = False) -> list[Step]:
    if len(bundle) > COMMISSIONING_FILE_SIZE:
        raise ValueError(f"bundle too large: {len(bundle)} > {COMMISSIONING_FILE_SIZE} bytes")
    aid, auth = COMMISSIONING_AID, f"-n 0 -t aes -k {ZERO}"
    steps = [] if app_exists else [
        Step(f"create commissioning application {aid}",
             f"hf mfdes createapp --aid {aid} --ks1 0B --dstalgo aes --numkeys 1"
             + (" --no-auth" if free else _auth(picc_auth))),
        Step(f"create file 0 ({COMMISSIONING_FILE_SIZE} bytes, plain, free read)",
             f"hf mfdes createfile --aid {aid} {auth} --fid 00 --size {COMMISSIONING_FILE_SIZE:06X} "
             "--amode plain --rrights free --wrights key0 --rwrights key0 --chrights key0"),
    ]
    return steps + [
        Step("write commissioning bundle",
             f"hf mfdes write --aid {aid} {auth} -m plain --fid 00 -d {bundle.hex().upper()}"),
        Step("read back (free read)", f"hf mfdes read --aid {aid} --fid 00 --no-auth -l {len(bundle):06X}",
             verify=bundle.hex().upper()),
    ]


# ------------------------------------------------------------ pm3 runner

ANSI = re.compile(r"\x1b\[[0-9;]*m")
ERROR_MARKERS = ("[!!]", "[-]", "[!] ")
ERROR_WORDS = re.compile(r"error|fail|can't|cannot|not found|denied|timeout", re.I)
UID_RE = re.compile(r"UID:\s*((?:[0-9A-Fa-f]{2}\s){6}[0-9A-Fa-f]{2})\b")
UID4_RE = re.compile(r"UID:\s*((?:[0-9A-Fa-f]{2}\s){3}[0-9A-Fa-f]{2})\b")
REAL_UID_RE = re.compile(r"Desfire UID\[7\]:\s*((?:[0-9A-Fa-f]{2}\s?){7})")
RANDOM = "RANDOM"          # what the station shows / compares for a random-UID card


def read_uid(info: str) -> tuple[str | None, bool]:
    """UID from `hf 14a info`: (7-byte hex, False), (4-byte random ID, True) or (None, False).
    A random-UID DESFire answers anticollision with 4 bytes starting 0x08, new every time."""
    m = UID_RE.search(info)
    if m:
        return m.group(1).replace(" ", "").upper(), False
    m = UID4_RE.search(info)
    if m and m.group(1).replace(" ", "").upper().startswith("08"):
        return m.group(1).replace(" ", "").upper(), True
    return None, False


def getuid_cmd(auth: str, aid: str | None = None) -> str:
    """GetCardUID (encrypted): the real UID — needs ANY key of the card (card master key, or
    key 2 = site UID key of an application)."""
    return f"hf mfdes getuid {auth}" + (f" --aid {aid}" if aid else "")


def parse_real_uid(out: str) -> str | None:
    m = REAL_UID_RE.search(out or "")
    return m.group(1).replace(" ", "").upper() if m else None


def random_uid_step(card_auth: str) -> Step:
    """SetConfiguration option 00, bit 1: random ID. IRREVERSIBLE — the card answers every
    anticollision with a new random 4-byte ID from then on."""
    return Step("switch on random UID (irreversible)", f"hf mfdes setconfig {card_auth} --param 00 --data 02")


def run_pm3(pm3: str, port: str | None, cmd: str, timeout: int = 60) -> str:
    argv = [pm3] + ([port] if port else []) + ["-c", cmd]
    # ONE stream, in the order the client wrote it: the client prints errors on stderr.
    # Appending stderr at the end would attach every error of a batch ("a; b; c") to the
    # LAST command (bench finding 2026-11-28: an allowed "delete app" error failed the
    # final read-back check).
    p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    return ANSI.sub("", p.stdout)


def looks_failed(out: str) -> bool:
    for line in out.splitlines():
        if (line.startswith(ERROR_MARKERS) or (line.startswith("[") and ERROR_WORDS.search(line))) \
                and "Session log" not in line:
            return True
    return False


def data_hex(out: str) -> str:
    """Hex bytes of a Proxmark file dump (the `| XX XX .. |` data columns), joined."""
    cols = re.findall(r"\|\s*((?:[0-9A-Fa-f]{2}\s+)+)\|", out)
    return "".join(c.replace(" ", "") for c in cols).upper()


def verified(out: str, expected_hex: str) -> bool:
    dump = data_hex(out)
    return expected_hex.upper() in dump or expected_hex.upper() in re.sub(r"\s", "", out).upper()


def step_ok(step: Step, out: str) -> bool:
    failed = looks_failed(out) or (step.verify is not None and not verified(out, step.verify))
    return step.expect == "any" or (failed if step.expect == "fail" else not failed)


CMD_MARK = re.compile(r"pm3 --> (.*)$")
AID_LINE = re.compile(r"\b([0-9A-Fa-f]{6})\b")


def run_pm3_batch(pm3: str, port: str | None, cmds: list[str], timeout: int = 90) -> list[str]:
    """Several commands in ONE client session ("a; b; c") — one USB connect instead of
    one per command. Returns the output of each command (split at the client's
    `pm3 --> <cmd>` echo lines)."""
    out = run_pm3(pm3, port, "; ".join(cmds), timeout=timeout)
    parts: list[list[str]] = []
    for line in out.splitlines():
        if CMD_MARK.search(line):
            parts.append([])
        elif parts:
            parts[-1].append(line)
    res = ["\n".join(p) for p in parts]
    return res + [""] * (len(cmds) - len(res))


def parse_aids(getaids_out: str) -> list[str]:
    """AIDs from `hf mfdes getaids` (lines after '--- AID list')."""
    aids, on = [], False
    for line in getaids_out.splitlines():
        if "AID list" in line:
            on = True
            continue
        if on and line.startswith("[+]"):
            aids += [a.upper() for a in AID_LINE.findall(line[3:])]
    return aids


def read_cmd(aid: str, fid: int, key_no: int | None = None, key_hex: str | None = None,
             length: int | None = None) -> str:
    """hf mfdes read: encrypted with a key, or plain with --no-auth (free read files)."""
    auth = f"-n {key_no} -t aes -k {key_hex} -m encrypt" if key_hex else "--no-auth"
    ln = f" -l {length:06X}" if length else ""
    return f"hf mfdes read --aid {aid} {auth} --fid {fid:02X}{ln}"


# ------------------------------------------------------------ parse client output

def _val(out: str, label: str) -> str | None:
    m = re.search(rf"{re.escape(label)}\s*:?\s*(.+)$", out, re.M)
    return m.group(1).strip() if m else None


def parse_14a(out: str) -> dict:
    """ISO 14443-A data from `hf 14a info`."""
    types = []
    on = False
    for line in out.splitlines():
        if "Possible types" in line:
            on = True
            continue
        if on:
            if line.startswith("[+]    "):
                types.append(line[3:].strip())
            else:
                on = False
    uid = UID_RE.search(out)

    def field(name):                       # "[+] ATQA: 03 44" — not the "---- ATS ----" headings
        m = re.search(rf"^\[\+\]\s+{name}:\s*(.+)$", out, re.M)
        return m.group(1).strip() if m else None
    return {"uid": uid.group(1).replace(" ", "") if uid else None, "atqa": field("ATQA"),
            "sak": field("SAK"), "ats": field("ATS"), "types": types,
            "manufacturer": next((ln[3:].strip() for ln in out.splitlines()
                                  if ln.startswith("[+]       ") and "SAK" not in ln), None)}


def parse_mfdes_info(out: str) -> dict:
    """DESFire data from `hf mfdes info` (version, memory, production, originality, PICC rights)."""
    hw = out.split("Hardware Information")[-1].split("Software Information")[0] if "Hardware Information" in out else ""
    sw = out.split("Software Information")[-1].split("Card capabilities")[0] if "Software Information" in out else ""
    rights = [(m.group(1).strip(), m.group(2).strip()) for m in
              re.finditer(r"\] (CMK [^:]+?)\s*:\s*(\w+)", out)]
    free = re.search(r"free memory on card\.*\s*(\d+) bytes", out)
    return {
        "batch": _val(out, "Batch number"), "production": _val(out, "Production date"),
        "product": _val(out, "Product type"),
        "hw_version": _val(hw, "Version"), "hw_storage": _val(hw, "Storage size"), "hw_raw": _val(hw, "raw"),
        "sw_version": _val(sw, "Version"), "sw_raw": _val(sw, "raw"),
        "capabilities": next((ln.strip() for ln in out.split("Card capabilities")[-1].splitlines()[1:2]), None)
        if "Card capabilities" in out else None,
        "originality": _val(out, "Signature verification"),
        "free_memory": int(free.group(1)) if free else None,
        "picc_key_type": (re.search(r"Key type\.*\s*(\S+)", out) or [None, None])[1], "picc_rights": rights,
        "applications": _val(out, "# applications."),
    }


def parse_lsfiles(out: str) -> list[dict]:
    """Rows of `hf mfdes lsfiles`: id, type, comm mode, access rights, size."""
    rows = []
    for m in re.finditer(r"^\[\+\]\s+([0-9A-F]{2}) \|[^|]*\| ([^|]+?)\s*\| (\w+)\s*\| ([^|]+?)\s*\| (.+)$", out, re.M):
        rows.append({"fid": m.group(1), "type": m.group(2), "mode": m.group(3), "rights": m.group(4),
                     "settings": m.group(5).strip()})
    return rows


def lsfiles_cmd(aid: str) -> str:
    return f"hf mfdes lsfiles --aid {aid} --no-auth"
