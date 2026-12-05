"""Test-wide guards (REQ-52, AC-51): tests never open a network connection or start `claude`.

Both guards are installed for every test except those marked `@pytest.mark.live`.
"""

import os
import re
import socket
import subprocess

import pytest

_CLAUDE_IN_COMMAND = re.compile(r"""(^|[\s"'\\/])claude(\.exe|\.cmd|\.bat|\.ps1)?($|[\s"'])""", re.IGNORECASE)


def _is_claude_command(args) -> bool:
    if isinstance(args, (str, bytes)):
        text = os.fsdecode(args)
        return bool(_CLAUDE_IN_COMMAND.search(text))
    try:
        first = os.fsdecode(list(args)[0])
    except (TypeError, IndexError):
        return False
    name = re.split(r"[\\/]", first)[-1].lower()
    return name in {"claude", "claude.exe", "claude.cmd", "claude.bat", "claude.ps1"}


def _network_blocked(*args, **kwargs):
    raise RuntimeError("network access is blocked in tests (mark the test @pytest.mark.live)")


_network_blocked._tallyproof_guard = True


@pytest.fixture(autouse=True)
def _offline_guards(request, monkeypatch):
    if request.node.get_closest_marker("live"):
        return

    monkeypatch.setattr(socket.socket, "connect", _network_blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _network_blocked)
    monkeypatch.setattr(socket, "getaddrinfo", _network_blocked)
    monkeypatch.setattr(socket, "create_connection", _network_blocked)

    original_init = subprocess.Popen.__init__

    def guarded_init(self, args, *a, **kw):
        if _is_claude_command(args):
            raise RuntimeError("starting `claude` is blocked in tests (mark the test @pytest.mark.live)")
        return original_init(self, args, *a, **kw)

    guarded_init._tallyproof_guard = True
    monkeypatch.setattr(subprocess.Popen, "__init__", guarded_init)
