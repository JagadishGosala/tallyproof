"""The extractor interface (DESIGN §5). Only modules in this package talk to models (REQ-16)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from tallyproof.models import OcrLine

ErrorKind = Literal["error", "timeout", "rate_limited", "cache_miss", "unavailable"]


class ExtractionError(Exception):
    """No model response: nothing is cached. The message names the cause (REQ-13, REQ-15)."""

    def __init__(self, kind: ErrorKind, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class ExtractionRequest:
    sha256: str
    role: Literal["primary", "second"]
    prompt_version: str
    prompt_text: str
    image_path: Path  # the preprocessed PNG
    ocr_lines: list[OcrLine] | None  # never sent for role "second" (REQ-14)
    output_schema: dict
    request_meta: dict  # preprocess version and quality metrics, stored in the record


@dataclass(frozen=True)
class ExtractionResponse:
    raw_text: str  # model output as returned
    backend: str
    model: str  # the requested model id
    prompt_version: str
    created_at: str  # UTC ISO-8601 seconds; from the record on replay
    request_meta: dict  # served_model; on replay also what was stored with the request


class Extractor(Protocol):
    backend: str
    model: str

    def extract(self, request: ExtractionRequest) -> ExtractionResponse: ...


def render_ocr_lines(lines: list[OcrLine]) -> str:
    """One `L07: <text>` per line (REQ-09)."""
    return "\n".join(f"{line.id}: {line.text}" for line in lines)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
