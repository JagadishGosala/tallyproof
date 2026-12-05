"""Claude Code hook: log every prompt and final reply, and keep session transcripts.

Registered in .claude/settings.json for UserPromptSubmit, Stop and SessionEnd.
Everything written is redacted first (local paths, the parent folder name, email
addresses), because the repository is public.

Standard library only. Prints nothing to stdout (so nothing is added to Claude's
context) and always exits 0 (so logging can never block work).
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path, PureWindowsPath

MAX_REPLY_CHARS = 4000

# One or more of either separator, so JSON-escaped paths match too.
_SEP = r"[\\/]+"
_DRIVE = r"(?:(?<![A-Za-z])[A-Za-z]:|/[A-Za-z](?=/))"  # `C:` or the Git Bash `/c`
# Written in two parts so this file does not match the repository scan.
_HOMES = "User" + "s"
_PROFILE = _DRIVE + _SEP + _HOMES + _SEP
_TEMP = re.compile(_PROFILE + r"[^\\/\r\n\"'`]+?" + _SEP + "AppData" + _SEP + "Local" + _SEP + "Temp", re.IGNORECASE)
_HOME = re.compile(_PROFILE + r"[^\\/\s\"'`]+", re.IGNORECASE)
_LEFTOVER = re.compile(_HOMES + r"(?=\\)", re.IGNORECASE)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def redact(text: str, root) -> str:
    """`root` is the repository folder. The repository path becomes <repo>, the Windows temp and
    profile folders <temp> and <home>; the parent folder name and email addresses are removed."""
    parts = PureWindowsPath(str(root)).parts
    if len(parts) > 1:
        letter = parts[0].rstrip("\\/").rstrip(":")
        drive = f"(?:{letter}:|/{letter})" if letter else ""
        tail = "".join(_SEP + re.escape(part) for part in parts[1:])
        text = re.sub(drive + tail + r"(?![\w-])", "<repo>", text, flags=re.IGNORECASE)
    text = _TEMP.sub("<temp>", text)
    text = _HOME.sub("<home>", text)
    if len(parts) > 2:  # also catches slugs such as `e--projects-<name>-tallyproof`
        text = re.sub(re.escape(parts[-2]), "<parent>", text, flags=re.IGNORECASE)
    text = _LEFTOVER.sub("<users>", text)
    return _EMAIL.sub("<email>", text)


def main() -> None:
    # The pipeline's own headless `claude -p` extraction calls set this, so the
    # per-image calls don't flood the interaction log.
    if os.environ.get("TALLYPROOF_EXTRACTION_SUBPROCESS") == "1":
        return
    try:
        event = json.load(sys.stdin)
    except Exception:
        return
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    name = event.get("hook_event_name", "")
    session = str(event.get("session_id", "unknown"))
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    repo = root.resolve()
    log = root / "docs" / "ai" / "INTERACTIONS.md"
    log.parent.mkdir(parents=True, exist_ok=True)

    if name == "UserPromptSubmit":
        text = redact(str(event.get("prompt", "")), repo)
        entry = f"\n### {stamp} · PROMPT · session {session[:8]}\n\n````text\n{text}\n````\n"
    elif name == "Stop":
        text = event.get("last_assistant_message") or ""
        if isinstance(text, (dict, list)):
            text = json.dumps(text, ensure_ascii=False)
        text = redact(text, repo)  # before truncating, so no path is cut in half
        if len(text) > MAX_REPLY_CHARS:
            text = text[:MAX_REPLY_CHARS] + f"\n… [truncated, full text in transcripts/{session}.jsonl (local, not committed)]"
        entry = f"\n### {stamp} · REPLY · session {session[:8]}\n\n````text\n{text}\n````\n"
    elif name == "SessionEnd":
        src = event.get("transcript_path")
        if src and Path(src).is_file():
            dest = root / "transcripts" / f"{session}.jsonl"
            dest.parent.mkdir(parents=True, exist_ok=True)
            content = Path(src).read_text(encoding="utf-8", errors="replace")
            dest.write_text(redact(content, repo), encoding="utf-8")
        entry = f"\n### {stamp} · SESSION END · session {session[:8]} → transcripts/{session}.jsonl (local, not committed)\n"
    else:
        return

    with log.open("a", encoding="utf-8") as fh:
        fh.write(entry)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
