"""Cache-first wrapper around a live backend (REQ-17, REQ-18)."""

from pathlib import Path

from tallyproof import cache
from tallyproof.extractors.base import ExtractionError, ExtractionRequest, ExtractionResponse, Extractor
from tallyproof.extractors.replay import ReplayExtractor


class CachedExtractor:
    def __init__(self, inner: Extractor, cache_dir: Path):
        self.inner, self.cache_dir = inner, Path(cache_dir)
        self.backend, self.model = inner.backend, inner.model
        self._replay = ReplayExtractor(self.backend, self.model, self.cache_dir)

    def extract(self, request: ExtractionRequest) -> ExtractionResponse:
        try:
            return self._replay.extract(request)
        except ExtractionError as miss:
            if miss.kind != "cache_miss":
                raise
        response = self.inner.extract(request)  # an ExtractionError here leaves nothing cached
        meta = {**request.request_meta, **response.request_meta}
        if request.role == "primary":
            lines = request.ocr_lines
            meta["ocr_lines"] = [line.model_dump(mode="json") for line in lines] if lines else None
        cache.write_record(
            cache.model_record_path(
                self.cache_dir, request.sha256, request.prompt_version, self.backend, self.model
            ),
            {
                "format": cache.FORMAT,
                "sha256": request.sha256,
                "role": request.role,
                "prompt_version": request.prompt_version,
                "backend": self.backend,
                "model": self.model,
                "created_at": response.created_at,
                "request_meta": meta,
                "raw_text": response.raw_text,
            },
        )
        return self._replay.extract(request)  # so live and replay return the same thing
