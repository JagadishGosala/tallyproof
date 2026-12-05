"""Live smoke test (task C3): two sample images through preprocess, OCR, both reads and validate().

Deselected by default. Run: uv run pytest -m live tests/live/test_live_smoke.py -s
Needs GEMINI_API_KEY and the `claude` CLI. Responses are written to cache/, so a re-run makes no
new call for anything already cached. At most MAX_CALLS calls per service are allowed in one run.
"""

import json
import subprocess
import tempfile
import time
from datetime import date
from pathlib import Path

import pytest

from tallyproof import cache, config, prompts
from tallyproof.extractors.base import ExtractionError, ExtractionRequest
from tallyproof.extractors.cached import CachedExtractor
from tallyproof.extractors.claude_code import ClaudeCodeExtractor
from tallyproof.extractors.gemini import GeminiExtractor, make_client
from tallyproof.ingest import list_documents
from tallyproof.models import Evidence, OcrLine, primary_schema, second_schema
from tallyproof.ocr import RapidOcrEngine, ocr_image
from tallyproof.parsing import ParseError, parse_primary, parse_second
from tallyproof.preprocess import prepare
from tallyproof.validate import validate

pytestmark = pytest.mark.live

IMAGES = ("X00016469671.jpg", "X51005361923.jpg")
MAX_CALLS = 2


class Budget:
    def __init__(self, name: str):
        self.name, self.used = name, 0

    def spend(self):
        if self.used >= MAX_CALLS:
            raise RuntimeError(f"{self.name}: call budget of {MAX_CALLS} reached")
        self.used += 1


def budgeted_runner(budget: Budget):
    def run(argv, **kwargs):
        budget.spend()
        return subprocess.run(argv, **kwargs)

    return run


def budgeted_client(budget: Budget):
    """Counts every request, including the retry after a 429 or 503."""

    def factory(api_key: str, timeout_ms: int):
        client = make_client(api_key, timeout_ms)
        original = client.models.generate_content

        def generate_content(**kwargs):
            budget.spend()
            return original(**kwargs)

        client.models.generate_content = generate_content
        return client

    return factory


def timed(timings: dict, name: str, step):
    start = time.perf_counter()
    try:
        return step()
    finally:
        timings[name] = round(time.perf_counter() - start, 1)


def read_document(document, work: Path, cache_dir: Path, engine, primary, second) -> list[str]:
    """Process one image, print what happened and return the problems found."""
    timings: dict[str, float] = {}
    problems: list[str] = []
    print(f"\n===== {document.rel_path}  sha256 {document.sha256[:12]}…")

    prepared = timed(timings, "preprocess", lambda: prepare(document.path, work))
    quality = prepared.quality
    print(f"crop: content {quality.content_width}x{quality.content_height}, "
          f"sharpness {quality.sharpness}, contrast {quality.contrast}")
    ocr = timed(timings, "ocr", lambda: ocr_image(prepared.png_path, document.sha256, engine, cache_dir))
    print(f"OCR lines: {len(ocr.lines)} (engine {engine.version})")

    meta = {"preprocess_version": config.PREPROCESS_VERSION, "quality": quality.model_dump()}
    responses = {}
    for role, extractor, schema in (("primary", primary, primary_schema()), ("second", second, second_schema())):
        request = ExtractionRequest(
            sha256=document.sha256,
            role=role,
            prompt_version=prompts.version(role),
            prompt_text=prompts.text(role),
            image_path=prepared.png_path,
            ocr_lines=(ocr.lines or None) if role == "primary" else None,
            output_schema=schema,
            request_meta=meta,
        )
        try:
            response = timed(timings, role, lambda e=extractor, r=request: e.extract(r))
        except ExtractionError as exc:
            problems.append(f"{document.rel_path} {role}: {exc.kind}: {exc}")
            print(f"{role}: FAILED ({exc.kind}) {exc}")
            responses[role] = (None, str(exc))
            continue
        path = cache.model_record_path(cache_dir, request.sha256, request.prompt_version,
                                       extractor.backend, extractor.model)
        print(f"{role}: served model {response.request_meta['served_model']}; record {path.name}")
        record = cache.read_record(path)
        shown = {**record, "request_meta": {k: v for k, v in record["request_meta"].items() if k != "ocr_lines"}}
        if record["request_meta"].get("ocr_lines"):
            shown["request_meta"]["ocr_lines"] = [
                f"{line['id']}: {line['text']}" for line in record["request_meta"]["ocr_lines"]
            ]
        print(json.dumps(shown, ensure_ascii=False, indent=1))
        responses[role] = (response, None)

    findings = None
    try:
        first, first_error = responses["primary"]
        other, other_error = responses["second"]
        parsed = parse_primary(first.raw_text) if first else None
        lines = first.request_meta.get("ocr_lines") if first else None
        evidence = Evidence(
            ocr_lines=[OcrLine.model_validate(line) for line in lines] if lines else None,
            primary=parsed,
            primary_error=first_error,
            second=parse_second(other.raw_text) if other else None,
            second_unavailable_reason=other_error,
            reference_date=date.fromisoformat(first.created_at[:10]) if first else date.today(),
        )
        findings = validate(evidence)
    except ParseError as exc:
        problems.append(f"{document.rel_path}: {exc}")
    if findings is not None:
        print(f"validate(): {len(findings)} finding(s)")
        for finding in findings:
            print(f"  [{finding.severity}] {finding.code} ({finding.field}): {finding.message}")
    print("timings (s):", timings)
    return problems


def test_two_samples_end_to_end():
    """C3 gate: valid primary and second-read records for two sample images."""
    claude, gemini = Budget("claude"), Budget("gemini")
    primary = CachedExtractor(ClaudeCodeExtractor(runner=budgeted_runner(claude)), config.CACHE_DIR)
    second = CachedExtractor(GeminiExtractor(client_factory=budgeted_client(gemini)), config.CACHE_DIR)
    documents = {d.rel_path: d for d in list_documents(config.SAMPLES_DIR)}
    engine = RapidOcrEngine()
    problems = []
    with tempfile.TemporaryDirectory(prefix="tallyproof-smoke-", ignore_cleanup_errors=True) as work:
        for name in IMAGES:
            problems += read_document(documents[name], Path(work), config.CACHE_DIR, engine, primary, second)
    print(f"\ncalls made: claude {claude.used}, gemini {gemini.used}")
    assert problems == []
