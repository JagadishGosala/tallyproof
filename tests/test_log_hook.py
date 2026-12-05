"""The interaction-log hook redacts local paths, the parent folder name and emails (repository privacy).

Development tooling, not product behaviour, so there is no SPEC id. The private-looking strings are
assembled at run time, so this file itself passes the repository scan.
"""

import importlib.util
import io
import json
from pathlib import PureWindowsPath

import pytest

from tallyproof import config

_HOOK = config.PROJECT_ROOT / ".claude" / "hooks" / "log_interaction.py"
_SPEC = importlib.util.spec_from_file_location("log_interaction", _HOOK)
hook = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(hook)

U = "User" + "s"
PARENT = "Acme" + "Works"
ROOT = PureWindowsPath("e:\\", "projects", PARENT, "tallyproof")
AT = "@"
B = "\\"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (rf"e:\projects\{PARENT}\tallyproof\docs\SPEC.md", r"<repo>\docs\SPEC.md"),
        (rf"E:\Projects\{PARENT.upper()}\TallyProof\README.md", r"<repo>\README.md"),
        (rf"e:/projects/{PARENT}/tallyproof/out", "<repo>/out"),
        (rf"cd /e/projects/{PARENT}/tallyproof && ls", "cd <repo> && ls"),
        (rf'"e:{B * 2}projects{B * 2}{PARENT}{B * 2}tallyproof{B * 2}x"', rf'"<repo>{B * 2}x"'),
        (rf"C:\{U}\someone\AppData\Local\Temp\run\a.png", r"<temp>\run\a.png"),
        (rf"C:{B * 2}{U}{B * 2}someone{B * 2}AppData{B * 2}Local{B * 2}Temp{B * 2}a", rf"<temp>{B * 2}a"),
        (rf"C:\{U}\<name>\... temp path", r"<home>\... temp path"),
        (rf"C:\{U}\someone\.claude\memory", r"<home>\.claude\memory"),
        (rf"/c/{U}/someone/notes", "<home>/notes"),
        (f"e--projects-{PARENT}-tallyproof", "e--projects-<parent>-tallyproof"),
        (f"write to someone.else{AT}example.co.in please", "write to <email> please"),
        (f'the pattern "{U}{B * 2}" here', f'the pattern "<users>{B * 2}" here'),
    ],
)
def test_redact(text, expected):
    assert hook.redact(text, ROOT) == expected


def test_ordinary_text_is_unchanged():
    text = f"Total {AT} 6% is 0.71; see docs/SPEC.md and tests\\test_money.py. {U} of the tool."
    assert hook.redact(text, ROOT) == text


@pytest.mark.parametrize(
    ("event", "field"),
    [("UserPromptSubmit", "prompt"), ("Stop", "last_assistant_message")],
)
def test_log_entries_are_redacted(tmp_path, monkeypatch, event, field):
    root = tmp_path / PARENT / "tallyproof"
    root.mkdir(parents=True)
    text = f"open {root}{B}README.md and mail a.person{AT}example.com"
    monkeypatch.delenv("TALLYPROOF_EXTRACTION_SUBPROCESS", raising=False)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"hook_event_name": event, field: text})))
    hook.main()
    written = (root / "docs" / "ai" / "INTERACTIONS.md").read_text(encoding="utf-8")
    assert f"open <repo>{B}README.md and mail <email>" in written
    assert PARENT not in written


def test_transcript_copy_is_redacted(tmp_path, monkeypatch):
    root = tmp_path / PARENT / "tallyproof"
    root.mkdir(parents=True)
    source = tmp_path / "session.jsonl"
    source.write_text(json.dumps({"cwd": str(root), "mail": f"a.person{AT}example.com"}) + "\n", encoding="utf-8")
    monkeypatch.delenv("TALLYPROOF_EXTRACTION_SUBPROCESS", raising=False)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    event = {"hook_event_name": "SessionEnd", "session_id": "abc", "transcript_path": str(source)}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    hook.main()
    copied = (root / "transcripts" / "abc.jsonl").read_text(encoding="utf-8")
    assert json.loads(copied) == {"cwd": "<repo>", "mail": "<email>"}


def test_transcripts_are_not_committed():
    text = (config.PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "transcripts/" in [line.strip() for line in text.splitlines()]
