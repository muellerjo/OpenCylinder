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

Verified on a real DESFire EV3 (2026-11-28): free create works without a key;
with a secret card master key nobody can formatpicc or delete other
organisations' applications; each organisation can delete its own application
(authenticated with that application's key).
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass

from argon2.low_level import Type, hash_secret_raw

INFO_AID = "4F434F"                  # "OCO" — OpenCylinder card info, free read
INFO_SIZE = 32
MAGIC = b"OC"
INFO_VERSION = 1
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


def encode_info(info: Info) -> bytes:
    t, m_log2, p = info.params
    body = MAGIC + struct.pack("<BBBBBB", INFO_VERSION, info.mode, KDF_ARGON2ID, t, m_log2, p) + info.salt
    return body + bytes(INFO_SIZE - len(body))


def parse_info(data: bytes) -> Info | None:
    if len(data) < 24 or data[:2] != MAGIC:
        return None
    version, mode, kdf, t, m_log2, p = struct.unpack_from("<BBBBBB", data, 2)
    if version != INFO_VERSION or kdf != KDF_ARGON2ID:
        return None
    return Info(mode, data[8:24], (t, m_log2, p))
