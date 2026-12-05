"""Batch A1 scaffold tests: offline test guards (AC-51) and CLI help (AC-40, help part)."""

import shutil
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# --- AC-51 (REQ-52): network and `claude` are blocked; live tests deselected by default ---


def test_socket_connect_is_blocked():
    """AC-51: socket.socket.connect raises inside tests."""
    # Check the guard is installed before touching the network, so a missing
    # guard fails here instead of opening a real connection.
    assert getattr(socket.socket.connect, "_tallyproof_guard", False), "socket guard not installed"
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match="network access is blocked"):
            s.connect(("127.0.0.1", 9))
    finally:
        s.close()


def test_dns_lookup_is_blocked():
    """AC-51: name resolution is blocked too (it is network access)."""
    assert getattr(socket.getaddrinfo, "_tallyproof_guard", False), "getaddrinfo guard not installed"
    with pytest.raises(RuntimeError, match="network access is blocked"):
        socket.getaddrinfo("example.com", 443)


@pytest.mark.parametrize(
    "args",
    [
        ["claude", "--version"],
        [r"C:\Tools\someone\AppData\Roaming\npm\claude.cmd", "-p", "hi"],
        ["/usr/local/bin/claude", "-p", "hi"],
        "claude -p hi",
    ],
)
def test_spawning_claude_is_blocked(args):
    """AC-51: starting a `claude` process raises inside tests."""
    assert getattr(subprocess.Popen.__init__, "_tallyproof_guard", False), "subprocess guard not installed"
    with pytest.raises(RuntimeError, match="`claude` is blocked"):
        subprocess.run(args, capture_output=True, shell=isinstance(args, str))


def test_other_subprocesses_still_run():
    """AC-51: the guard targets `claude` only; other processes (e.g. Python) still start."""
    result = subprocess.run([sys.executable, "-c", "print('ok')"], capture_output=True, text=True)
    assert result.stdout.strip() == "ok"


def test_live_tests_deselected_by_default(tmp_path):
    """AC-51: with the project's pytest settings, a @pytest.mark.live test is deselected by default."""
    test_file = tmp_path / "test_marker_probe.py"
    test_file.write_text(
        textwrap.dedent(
            """
            import pytest

            @pytest.mark.live
            def test_live_probe():
                pass

            def test_plain_probe():
                pass
            """
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest",
            "-c", str(PROJECT_ROOT / "pyproject.toml"),
            "--rootdir", str(tmp_path),
            "-p", "no:cacheprovider",
            "--collect-only", "-q",
            str(test_file),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    out = result.stdout
    assert "test_plain_probe" in out
    assert "test_live_probe" not in out
    assert "1 deselected" in out


# --- AC-40 (REQ-41), help part: `tallyproof --help` and `run --help` exit 0 ---


@pytest.mark.parametrize("argv", [["--help"], ["run", "--help"], ["eval", "--help"]])
def test_cli_help_exits_zero(argv, capsys):
    """AC-40 (help part): help for the CLI and its subcommands exits with code 0."""
    from tallyproof.cli import main

    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 0
    assert "usage:" in capsys.readouterr().out


def test_console_script_help_exits_zero():
    """AC-40 (help part): the installed `tallyproof` console script runs and prints help."""
    exe = shutil.which("tallyproof")
    assert exe is not None, "`tallyproof` console script is not installed"
    result = subprocess.run([exe, "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert "run" in result.stdout and "eval" in result.stdout
