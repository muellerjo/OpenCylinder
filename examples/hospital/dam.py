"""DESFire EV2/EV3 Delegated Application Management (DAM) — the card owner's part.

Implementation: ocmanager.protocol.dam (shared with the manager; see there for
the grant layout). This module keeps the names the example scripts use.

  python3 dam.py            # self-test against the recorded Proxmark trace
"""

import _protocol  # noqa: F401  (import path to the shared protocol package)
from ocmanager.protocol.dam import (CMD_CREATE_DELEGATED_APP, dammac, enck, grant, part1,  # noqa: F401
                                    self_test)
from ocmanager.protocol.dam import DEV_DAM_AUTH_KEY as DAM_AUTH_KEY  # noqa: F401
from ocmanager.protocol.dam import DEV_DAM_ENC_KEY as DAM_ENC_KEY  # noqa: F401
from ocmanager.protocol.dam import DEV_DAM_MAC_KEY as DAM_MAC_KEY  # noqa: F401

if __name__ == "__main__":
    print("DAM self-test (Proxmark trace):", "PASS" if self_test() else "FAIL")
