"""Claude Code hook: log every prompt and final reply, and keep session transcripts.

Registered in .claude/settings.json for UserPromptSubmit, Stop and SessionEnd.
Standard library only. Prints nothing to stdout (so nothing is added to Claude's
context) and always exits 0 (so logging can never block work).
"""
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

MAX_REPLY_CHARS = 4000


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
    log = root / "docs" / "ai" / "INTERACTIONS.md"
    log.parent.mkdir(parents=True, exist_ok=True)

    if name == "UserPromptSubmit":
        text = event.get("prompt", "")
        entry = f"\n### {stamp} · PROMPT · session {session[:8]}\n\n````text\n{text}\n````\n"
    elif name == "Stop":
        text = event.get("last_assistant_message") or ""
        if isinstance(text, (dict, list)):
            text = json.dumps(text, ensure_ascii=False)
        if len(text) > MAX_REPLY_CHARS:
            text = text[:MAX_REPLY_CHARS] + f"\n… [truncated, full text in transcripts/{session}.jsonl]"
        entry = f"\n### {stamp} · REPLY · session {session[:8]}\n\n````text\n{text}\n````\n"
    elif name == "SessionEnd":
        src = event.get("transcript_path")
        if src and Path(src).is_file():
            dest = root / "transcripts" / f"{session}.jsonl"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
        entry = f"\n### {stamp} · SESSION END · session {session[:8]} → transcripts/{session}.jsonl\n"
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
