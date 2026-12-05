"""get_extractor(role, offline): the only way the pipeline obtains a model reader (REQ-16, REQ-19)."""

from pathlib import Path
from typing import Literal

from tallyproof import config
from tallyproof.extractors.base import Extractor
from tallyproof.extractors.cached import CachedExtractor
from tallyproof.extractors.replay import ReplayExtractor


def _configured(role: str) -> tuple[str, str]:
    if role == "primary":
        return config.PRIMARY_BACKEND, config.CLAUDE_MODEL
    if role == "second":
        return config.SECOND_BACKEND, config.GEMINI_MODEL
    raise ValueError(f"unknown role: {role!r}")


def _live(backend: str) -> Extractor:
    # Imported here so that offline runs load no model SDK.
    if backend == "claude-code":
        from tallyproof.extractors.claude_code import ClaudeCodeExtractor

        return ClaudeCodeExtractor()
    if backend == "gemini":
        from tallyproof.extractors.gemini import GeminiExtractor

        return GeminiExtractor()
    raise ValueError(f"unknown backend: {backend!r}")


def get_extractor(
    role: Literal["primary", "second"], offline: bool, cache_dir: Path = config.CACHE_DIR
) -> Extractor:
    backend, model = _configured(role)
    if offline:
        return ReplayExtractor(backend, model, cache_dir)
    return CachedExtractor(_live(backend), cache_dir)
