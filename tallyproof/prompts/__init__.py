"""Versioned prompts (REQ-21). A prompt change means a new file `<name>_v<N+1>.md` and a bump here."""

from pathlib import Path

CURRENT = {"primary": 1, "second": 1}


def version(name: str) -> str:
    """The current prompt version, e.g. "primary-v1": part of the cache key and the source columns."""
    return f"{name}-v{CURRENT[name]}"


def text(name: str) -> str:
    return (Path(__file__).parent / f"{name}_v{CURRENT[name]}.md").read_text(encoding="utf-8")
