# ruff: noqa: INP001
"""
Demo-only outage switch for a disposable Home Assistant process.

Put this directory on PYTHONPATH when starting Home Assistant. While the flag
file exists, outbound HTTPS connections (port 443) fail as if the upstream were
unreachable; local connections are unaffected. Delete the flag file to restore
access.
"""

import os
import socket

FLAG = os.environ.get(
    "EEP_DEMO_OFFLINE_FLAG",
    "/tmp/european-electricity-prices-demo/offline",  # noqa: S108
)
_real_connect = socket.socket.connect


def _connect(self, address):  # noqa: ANN001, ANN202
    if (
        isinstance(address, tuple) and address[1:2] == (443,) and os.path.exists(FLAG)  # noqa: PTH110
    ):
        raise ConnectionRefusedError(111, "demo outage")
    return _real_connect(self, address)


socket.socket.connect = _connect
