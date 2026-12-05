"""`tallyproof run` (REQ-41; SPEC §10). Gate: AC-40."""

import logging
import re

import pytest

from builders import e2e_folder
from tallyproof import config
from tallyproof.cli import main

SUMMARY = re.compile(
    r"^6 documents: FAILED 3, LOW 1, MEDIUM 0, HIGH 2\. Wrote (.+)/receipts\.csv and \1/line_items\.csv\n$"
)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    folder, cache_dir = e2e_folder(tmp_path)
    monkeypatch.setattr(config, "CACHE_DIR", cache_dir)
    return folder


def test_offline_run(folder, tmp_path, capsys):
    """AC-40: one stdout line; one stderr line per document; exit 0 even with FAILED rows."""
    out = tmp_path / "out" / "deeper"
    assert main(["run", str(folder), "--out", str(out), "--offline"]) == 0
    captured = capsys.readouterr()
    assert SUMMARY.match(captured.out), captured.out
    assert (out / "receipts.csv").exists() and (out / "line_items.csv").exists()
    lines = captured.err.splitlines()
    for name in ("a.png", "b.png", "c.png", "corrupt.png", "dup_of_a.png", "scan.pdf"):
        assert sum(line.startswith(f"{name}: ") for line in lines) == 1, name
    assert "a.png: HIGH, 0 findings, cache hit" in lines
    assert any("notes.txt" in line for line in lines)


def test_two_runs_leave_one_log_handler(folder, tmp_path, capsys):
    for _ in range(2):
        main(["run", str(folder), "--out", str(tmp_path / "out"), "--offline"])
    assert sum(line.startswith("a.png: ") for line in capsys.readouterr().err.splitlines()) == 2
    assert logging.getLogger("tallyproof").handlers == []


def test_missing_input_folder(tmp_path, capsys):
    """AC-40: exit 1 with a message."""
    assert main(["run", str(tmp_path / "absent"), "--out", str(tmp_path / "out"), "--offline"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "input folder not found" in captured.err


def test_unwritable_output(folder, tmp_path, capsys):
    """REQ-41: a fatal error, before any document is processed."""
    (tmp_path / "taken").write_text("a file, not a folder", encoding="utf-8")
    assert main(["run", str(folder), "--out", str(tmp_path / "taken"), "--offline"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "cannot write" in captured.err
    assert "a.png:" not in captured.err


@pytest.mark.parametrize("argv", [["run"], ["run", "somewhere"], []])
def test_usage_errors(argv):
    """REQ-41: exit 2."""
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 2
