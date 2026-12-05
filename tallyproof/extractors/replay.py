"""Cache-only backend, used by `--offline` and by the cache-first wrapper (REQ-18, REQ-19)."""

from pathlib import Path

from tallyproof import cache
from tallyproof.extractors.base import ExtractionError, ExtractionRequest, ExtractionResponse


class ReplayExtractor:
    def __init__(self, backend: str, model: str, cache_dir: Path):
        self.backend, self.model, self.cache_dir = backend, model, Path(cache_dir)

    def extract(self, request: ExtractionRequest) -> ExtractionResponse:
        path = cache.model_record_path(
            self.cache_dir, request.sha256, request.prompt_version, self.backend, self.model
        )
        record = cache.read_record(path)
        if record is None:
            raise ExtractionError("cache_miss", "no cached response for this image")
        return ExtractionResponse(
            raw_text=record["raw_text"],
            backend=record["backend"],
            model=record["model"],
            prompt_version=record["prompt_version"],
            created_at=record["created_at"],
            request_meta=record["request_meta"],
        )
