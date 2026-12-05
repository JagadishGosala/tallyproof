"""Cache keys, model and OCR record formats, atomic read and write (REQ-17, REQ-18; SPEC Rev-39, Rev-43, Rev-47).

Records hold only what is listed here: never keys, headers or environment values (REQ-22).
"""

import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from tallyproof import config
from tallyproof.models import OcrLine

FORMAT = 1
_HASH_LENGTH = 8  # characters of the constants hash in an OCR file name


# Config constants that decide which OCR lines come out (Rev-47). Matched by name, so a constant
# added later (task C1) is covered without a change here. OCR_THREADS only affects speed.
_OCR_PREFIXES = ("PREPROCESS_", "CROP_", "OCR_")
_OCR_NAMES = frozenset({"MAX_LONG_EDGE"})
_OCR_IGNORED = frozenset({"OCR_THREADS"})


def ocr_preprocessing() -> dict:
    """The preprocessing and OCR constants to pass to the OCR cache functions."""
    return {
        name: getattr(config, name)
        for name in sorted(dir(config))
        if (name.startswith(_OCR_PREFIXES) or name in _OCR_NAMES) and name not in _OCR_IGNORED
    }


def model_record_path(cache_dir: Path, sha256: str, prompt_version: str, backend: str, model: str) -> Path:
    """`<sha256>__<prompt-version>__<backend>-<model>.json`, with the requested model id."""
    return Path(cache_dir) / f"{sha256}__{prompt_version}__{backend}-{model}.json"


def ocr_record_path(cache_dir: Path, sha256: str, engine_version: str, preprocessing: dict) -> Path:
    """`<sha256>__ocr-<engine version>-<hash of the preprocessing and OCR constants>.json`."""
    canonical = json.dumps(preprocessing, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:_HASH_LENGTH]
    return Path(cache_dir) / f"{sha256}__ocr-{engine_version}-{digest}.json"


def read_record(path: Path) -> dict | None:
    """The record, or None if there is no file."""
    try:
        content = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return json.loads(content)


def write_record(path: Path, record: dict) -> None:
    """Write atomically: a temporary file in the same folder, then a rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def read_ocr(cache_dir: Path, sha256: str, engine_version: str, preprocessing: dict) -> list[OcrLine] | None:
    """The cached OCR lines (possibly none), or None if this image was not cached under these settings."""
    record = read_record(ocr_record_path(cache_dir, sha256, engine_version, preprocessing))
    if record is None:
        return None
    return [OcrLine.model_validate(line) for line in record["lines"]]


def write_ocr(
    cache_dir: Path, sha256: str, engine_version: str, preprocessing: dict, lines: list[OcrLine]
) -> None:
    write_record(
        ocr_record_path(cache_dir, sha256, engine_version, preprocessing),
        {
            "format": FORMAT,
            "sha256": sha256,
            "engine_version": engine_version,
            "preprocessing": preprocessing,
            "lines": [line.model_dump(mode="json") for line in lines],
        },
    )


def cached_ocr(
    cache_dir: Path,
    sha256: str,
    engine_version: str,
    preprocessing: dict,
    run: Callable[[], list[OcrLine]],
) -> list[OcrLine]:
    """Cache-first OCR: `run` is called only on a miss; if it raises, nothing is written."""
    lines = read_ocr(cache_dir, sha256, engine_version, preprocessing)
    if lines is None:
        lines = run()
        write_ocr(cache_dir, sha256, engine_version, preprocessing, lines)
    return lines
