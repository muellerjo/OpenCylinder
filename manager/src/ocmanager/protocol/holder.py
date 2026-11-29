"""The card belongs to its holder: optional PIN protection, no organisation in the middle.

Every organisation adds its own application freely (card key settings 0x0F:
free create; each organisation deletes only its own application with that
application's own key). What a PIN protects is the CARD itself:

  open card   factory card master key — anyone with a reader can erase it
  PIN card    card master key = Argon2id(PIN, salt): erasing, resetting, changing
              or removing the PIN needs the holder's PIN — at ANY manager

The salt and the KDF parameters live in a small, freely readable OpenCylinder
info application on the card (AID 4F434F), so every manager can derive the key
from the PIN without asking anybody. The info application's own key is the
same card key, so nobody can change the salt behind the holder's back.

Optional printed BACKUP CODE (info version 2): the card key, wrapped (AES key
wrap, RFC 3394) with a key derived from a random 20-character code (100 bits),
is stored in the info file too. The code works wherever the PIN is asked. The
wrapped key is public, so the code must be high-entropy; the PIN itself is NOT
wrapped anywhere (6 digits could be brute-forced offline).

Verified on a real DESFire EV3 (2026-11-28): free create works without a key;
with a secret card master key nobody can formatpicc or delete other
organisations' applications; each organisation can delete its own application
(authenticated with that application's key).
"""

from __future__ import annotations

import os
import secrets
import struct
from dataclasses import dataclass

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap, aes_key_unwrap, aes_key_wrap

INFO_AID = "4F434F"                  # "OCO" — OpenCylinder card info, free read
INFO_SIZE = 64                       # version 2 (version-1 cards have a 32-byte file)
MAGIC = b"OC"
INFO_VERSION = 2
FLAG_BACKUP = 0x01
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I: easy to read and type
CODE_LEN = 20                                         # 20 x 5 bits = 100 bits
MODE_PIN = 1
KDF_ARGON2ID = 1
# Argon2id: 3 passes, 64 MiB, 1 lane -> ~0.3-1 s per guess; with a 6-digit PIN an attacker
# who recorded a reset over the air needs days per card (see README / spec).
DEFAULT_PARAMS = (3, 16, 1)          # time cost, log2(memory KiB), parallelism
MIN_PIN = 6

ZERO_DES = "0000000000000000"
FACTORY_AUTH = "-n 0 -t 2tdea -k " + "00" * 16      # works for a genuine factory card (DES zero)
SETTINGS_FREE = "0F"


@dataclass(frozen=True)
class Info:
    mode: int
    salt: bytes
    params: tuple[int, int, int]
    wrapped: bytes | None = None        # card key wrapped with the backup code (24 bytes)
    version: int = INFO_VERSION

    @property
    def has_backup(self) -> bool:
        return self.wrapped is not None


def check_pin(pin: str) -> str:
    pin = (pin or "").strip()
    if len(pin) < MIN_PIN or not pin.isdigit():
        raise ValueError(f"the PIN must have at least {MIN_PIN} digits")
    return pin


def derive_key(pin: str, salt: bytes, params: tuple[int, int, int] = DEFAULT_PARAMS) -> str:
    """AES-128 card master key (hex) from the holder's PIN."""
    t, m_log2, p = params
    return hash_secret_raw(pin.encode(), b"OpenCylinder card PIN v1" + salt, time_cost=t,
                           memory_cost=1 << m_log2, parallelism=p, hash_len=16, type=Type.ID).hex().upper()


def new_info(params: tuple[int, int, int] = DEFAULT_PARAMS) -> Info:
    return Info(MODE_PIN, os.urandom(16), params)


# ------------------------------------------------------------------ backup code

def new_backup_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
    return "-".join(raw[i:i + 5] for i in range(0, CODE_LEN, 5))


def normalize_code(code: str) -> str:
    return "".join(c for c in (code or "").upper() if c.isalnum())


def looks_like_code(secret: str) -> bool:
    n = normalize_code(secret)
    return len(n) == CODE_LEN and not n.isdigit()


def _code_kek(code: str, salt: bytes, params) -> bytes:
    t, m_log2, p = params
    return hash_secret_raw(normalize_code(code).encode(), b"OpenCylinder backup code v1" + salt, time_cost=t,
                           memory_cost=1 << m_log2, parallelism=p, hash_len=16, type=Type.ID)


def with_backup(info: Info, card_key: str, code: str) -> Info:
    """The same info, plus the card key wrapped with the backup code."""
    w = aes_key_wrap(_code_kek(code, info.salt, info.params), bytes.fromhex(card_key))
    return Info(info.mode, info.salt, info.params, w)


def key_from_secret(info: Info, secret: str) -> str:
    """Card key from the holder's PIN or backup code (ValueError if a code is wrong)."""
    if looks_like_code(secret):
        if not info.has_backup:
            raise ValueError("this card has no backup code — enter the PIN")
        try:
            return aes_key_unwrap(_code_kek(secret, info.salt, info.params), info.wrapped).hex().upper()
        except InvalidUnwrap:
            raise ValueError("wrong backup code") from None
    return derive_key(check_pin(secret), info.salt, info.params)


# ------------------------------------------------------------------ the info file

def encode_info(info: Info) -> bytes:
    t, m_log2, p = info.params
    flags = FLAG_BACKUP if info.wrapped else 0
    body = MAGIC + struct.pack("<BBBBBB", INFO_VERSION, info.mode, KDF_ARGON2ID, t, m_log2, p) + info.salt
    body += bytes([flags]) + bytes(7) + (info.wrapped or bytes(24))
    return body + bytes(INFO_SIZE - len(body))


def parse_info(data: bytes) -> Info | None:
    if len(data) < 24 or data[:2] != MAGIC:
        return None
    version, mode, kdf, t, m_log2, p = struct.unpack_from("<BBBBBB", data, 2)
    if version not in (1, 2) or kdf != KDF_ARGON2ID:
        return None
    wrapped = None
    if version >= 2 and len(data) >= 56 and data[24] & FLAG_BACKUP:
        wrapped = bytes(data[32:56])
    return Info(mode, data[8:24], (t, m_log2, p), wrapped, version)
