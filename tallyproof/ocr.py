"""RapidOCR → numbered lines, with the per-image OCR cache (REQ-07, REQ-08; SPEC Rev-36, Rev-39).

An engine is any callable `engine(bgr_array) -> [(four corner points, text, score), ...]` with a
`version` attribute, so tests can inject one.
"""

import logging
from dataclasses import dataclass
from functools import cached_property
from importlib import metadata
from pathlib import Path

import numpy as np
from PIL import Image

from tallyproof import cache, config
from tallyproof.models import OcrLine

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class OcrResult:
    lines: list[OcrLine]

    @property
    def available(self) -> bool:
        return bool(self.lines)


class RapidOcrEngine:
    """The default engine. RapidOCR is imported and loaded only when first used."""

    def __init__(self, rapidocr_cls=None):
        self._cls = rapidocr_cls

    @property
    def version(self) -> str:
        return metadata.version("rapidocr")

    @cached_property
    def _engine(self):
        cls = self._cls
        if cls is None:
            from rapidocr import RapidOCR as cls
        return cls(
            params={
                "Global.log_level": "error",
                "EngineConfig.onnxruntime.intra_op_num_threads": config.OCR_THREADS,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
        )

    def __call__(self, array: np.ndarray) -> list[tuple[list, str, float]]:
        result = self._engine(array)
        if result.txts is None:
            return []
        return [
            (box.tolist(), text, float(score))
            for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True)
        ]


def read_lines(png_path: Path, engine) -> list[OcrLine]:
    """Kept lines, top to bottom then left to right, numbered. Engine errors propagate."""
    with Image.open(png_path) as image:
        array = np.asarray(image.convert("RGB"))[:, :, ::-1]  # BGR
    kept = [item for item in engine(array) if item[2] >= config.OCR_MIN_LINE_SCORE]
    kept.sort(key=lambda item: (min(y for _, y in item[0]), min(x for x, _ in item[0])))
    width = max(2, len(str(len(kept))))
    return [
        OcrLine(
            id=f"L{number:0{width}d}",
            text=text,
            score=score,
            box=tuple((float(x), float(y)) for x, y in box),
        )
        for number, (box, text, score) in enumerate(kept, start=1)
    ]


def _failed(png_path: Path, exc: Exception) -> OcrResult:
    log.warning("OCR failed for %s (%s)", Path(png_path).name, type(exc).__name__)
    return OcrResult(lines=[])


def run_ocr(png_path: Path, engine) -> OcrResult:
    """Without the cache. A failure leaves the document without OCR (REQ-08)."""
    try:
        return OcrResult(lines=read_lines(png_path, engine))
    except Exception as exc:  # whatever the engine raises, the document continues
        return _failed(png_path, exc)


def ocr_image(png_path: Path, sha256: str, engine, cache_dir: Path) -> OcrResult:
    """Cache-first (Rev-39): a cached result is used without running OCR; errors are not cached."""
    try:
        lines = cache.cached_ocr(
            cache_dir, sha256, engine.version, cache.ocr_preprocessing(), lambda: read_lines(png_path, engine)
        )
    except Exception as exc:
        return _failed(png_path, exc)
    return OcrResult(lines=lines)
