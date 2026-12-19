# ruff: noqa: INP001
"""
Demo-only outage switch for a disposable Home Assistant process.

Put this directory on PYTHONPATH when starting Home Assistant. While the flag
file exists, outbound HTTPS connections (port 443) fail as if the upstream were
unreachable; local connections are unaffected. If the flag file lists host
names (whitespace separated), only connections to those hosts fail, so one data
source can be taken down while the others work. Delete the flag file to
restore access.
"""

import os
import socket

FLAG = os.environ.get(
    "GEP_DEMO_OFFLINE_FLAG",
    "/tmp/german-electricity-prices-demo/offline",  # noqa: S108
)
_real_connect = socket.socket.connect


def _blocked_addresses() -> set[str] | None:
    """Return None to block every host, else the IP addresses of the listed hosts."""
    # os.open is not watched by Home Assistant's blocking-call detector.
    descriptor = os.open(FLAG, os.O_RDONLY)
    try:
        hosts = os.read(descriptor, 65536).decode().split()
    finally:
        os.close(descriptor)
    if not hosts:
        return None
    addresses = set()
    for host in hosts:
        try:
            addresses |= {
                info[4][0] for info in socket.getaddrinfo(host, 443, socket.AF_UNSPEC)
            }
        except OSError:
            continue
    return addresses


def _connect(self, address):  # noqa: ANN001, ANN202
    if (
        isinstance(address, tuple) and address[1:2] == (443,) and os.path.exists(FLAG)  # noqa: PTH110
    ):
        blocked = _blocked_addresses()
        if blocked is None or address[0] in blocked:
            raise ConnectionRefusedError(111, "demo outage")
    return _real_connect(self, address)


socket.socket.connect = _connect
