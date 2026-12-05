"""Primary backend: `claude -p` as a subprocess (REQ-09, REQ-11; SPEC Rev-34, Rev-40–Rev-42, Rev-45, Rev-46, Rev-49).

All wording sent to the model is in the versioned prompt template; this module only fills it.
"""

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from tallyproof import config
from tallyproof.extractors.base import (
    ExtractionError,
    ExtractionRequest,
    ExtractionResponse,
    render_ocr_lines,
    utc_now,
)
from tallyproof.parsing import ParseError, parse_primary

_FLAGS = ("--safe-mode", "--no-session-persistence", "--strict-mcp-config")
# The only CLAUDE* variables passed on (Rev-40).
_KEPT_ENV = frozenset({"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH"})
# API keys are never handed to the subprocess (Rev-45).
_DROPPED_ENV = frozenset({"ANTHROPIC_API_KEY", "GEMINI_API_KEY"})


def _environment(parent: Mapping[str, str]) -> dict[str, str]:
    env = {
        name: value
        for name, value in parent.items()
        if name.upper() not in _DROPPED_ENV
        and (not name.upper().startswith("CLAUDE") or name.upper() in _KEPT_ENV)
    }
    env["TALLYPROOF_EXTRACTION_SUBPROCESS"] = "1"
    return env


def _prompt(request: ExtractionRequest, image: Path) -> str:
    """Fill the template: `{image_path}`, then the block between [[IF_OCR]], [[ELSE]] and [[END]].

    OCR text is inserted last, so nothing printed on a document is read as a placeholder.
    """
    head, has_if, rest = request.prompt_text.partition("[[IF_OCR]]\n")
    with_ocr, has_else, rest = rest.partition("[[ELSE]]\n")
    without_ocr, has_end, tail = rest.partition("[[END]]\n")
    if not (has_if and has_else and has_end and "{image_path}" in head and "{ocr_lines}" in with_ocr):
        raise ValueError("incomplete prompt template")
    if request.ocr_lines:
        block = with_ocr.replace("{ocr_lines}", render_ocr_lines(request.ocr_lines))
    else:
        block = without_ocr
    return head.replace("{image_path}", str(image)) + block + tail


def _served_model(usage: object, requested: str) -> str:
    """The `modelUsage` entry with the most output tokens, else the requested id (Rev-42)."""
    if not isinstance(usage, dict):
        return requested
    tokens = {
        name: entry["outputTokens"]
        for name, entry in usage.items()
        if isinstance(entry, dict) and isinstance(entry.get("outputTokens"), int)
    }
    return max(tokens, key=tokens.get) if tokens else requested


class ClaudeCodeExtractor:
    backend = "claude-code"

    def __init__(
        self,
        model: str = config.CLAUDE_MODEL,
        runner: Callable | None = None,
        environ: Mapping[str, str] | None = None,
    ):
        self.model = model
        self._runner = runner
        self._environ = environ

    def extract(self, request: ExtractionRequest) -> ExtractionResponse:
        if request.role != "primary":
            raise ValueError("the claude-code backend only does the primary read")
        envelope = self._call(request)
        if envelope.get("is_error"):
            raise ExtractionError("error", f"claude reported an error: {envelope.get('subtype')}")
        structured = envelope.get("structured_output")
        if structured is None:
            raise ExtractionError("error", "invalid output: claude returned no structured_output")
        raw_text = json.dumps(structured, ensure_ascii=False)
        try:
            parse_primary(raw_text)
        except ParseError as exc:  # a failure, so it is never cached (Rev-49)
            raise ExtractionError("error", "invalid output: claude reply does not match the schema") from exc
        return ExtractionResponse(
            raw_text=raw_text,
            backend=self.backend,
            model=self.model,
            prompt_version=request.prompt_version,
            created_at=utc_now(),
            request_meta={"served_model": _served_model(envelope.get("modelUsage"), self.model)},
        )

    def _call(self, request: ExtractionRequest) -> dict:
        runner = self._runner or subprocess.run
        # The working directory holds only the image, so no project instructions are picked up.
        # A cleanup error must not replace the real result or error.
        with tempfile.TemporaryDirectory(prefix="tallyproof-", ignore_cleanup_errors=True) as folder:
            image = Path(folder) / "receipt.png"
            shutil.copyfile(request.image_path, image)
            argv = [
                shutil.which("claude") or "claude", "-p",
                "--model", self.model,
                "--tools", "Read",
                "--allowedTools", "Read",
                "--output-format", "json",
                "--json-schema", json.dumps(request.output_schema, separators=(",", ":")),
                "--add-dir", folder,
                *_FLAGS,
            ]
            try:
                done = runner(
                    argv,
                    input=_prompt(request, image),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    cwd=folder,
                    env=_environment(os.environ if self._environ is None else self._environ),
                    timeout=config.CLAUDE_TIMEOUT_S,
                )
            except subprocess.TimeoutExpired as exc:
                raise ExtractionError("timeout", f"claude timed out after {config.CLAUDE_TIMEOUT_S} s") from exc
            except OSError as exc:
                raise ExtractionError("unavailable", f"claude could not be started ({type(exc).__name__})") from exc
        if done.returncode != 0:
            raise ExtractionError("error", f"claude exited with code {done.returncode}")
        try:
            envelope = json.loads(done.stdout)
        except json.JSONDecodeError as exc:
            raise ExtractionError("error", "invalid output: claude did not return JSON") from exc
        if not isinstance(envelope, dict):
            raise ExtractionError("error", "invalid output: claude did not return a JSON object")
        return envelope
