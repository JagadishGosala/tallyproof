"""Per-document orchestration: ingest → preprocess → OCR → both reads → validate → band (DESIGN §2).

This is the only module that wires the I/O stages together. It talks to models only through the
extractors. Results are returned in input order and contain nothing that depends on the time of the
run: the reference date is the primary record's `created_at`.
"""

import logging
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from tallyproof import cache, config, prompts
from tallyproof.confidence import assign_band
from tallyproof.extractors import get_extractor
from tallyproof.extractors.base import ExtractionError, ExtractionRequest, ExtractionResponse, Extractor
from tallyproof.ingest import Document, list_documents
from tallyproof.models import Evidence, OcrLine, Quality, primary_schema, second_schema
from tallyproof.ocr import RapidOcrEngine, ocr_image
from tallyproof.output import DocumentResult
from tallyproof.parsing import ParseError, parse_primary, parse_second
from tallyproof.preprocess import ImageDecodeError, prepare
from tallyproof.validate import validate

log = logging.getLogger(__name__)


@dataclass
class _Run:
    offline: bool
    cache_dir: Path
    work_dir: Path
    primary: Extractor
    second: Extractor
    ocr_engine: object
    ocr_lock: threading.Lock  # one OCR at a time: the engine is shared between the workers


def _source(response: ExtractionResponse) -> str:
    """`<backend>-<served model>/<prompt-version>` (§8.1, Rev-42)."""
    served = response.request_meta.get("served_model") or response.model
    return f"{response.backend}-{served}/{response.prompt_version}"


def _judge(evidence: Evidence, document: Document, **values) -> DocumentResult:
    findings = validate(evidence)
    return DocumentResult(
        rel_path=document.rel_path,
        sha256=document.sha256,
        band=assign_band(findings, evidence),
        findings=findings,
        evidence=evidence,
        **values,
    )


def _failed(document: Document, message: str, **values) -> DocumentResult:
    evidence = Evidence(
        ocr_lines=None,
        primary=None,
        primary_error=message,
        second=None,
        reference_date=date.min,  # no response, so no date is ever checked
    )
    return _judge(evidence, document, **values)


def _record_exists(run: _Run, extractor: Extractor, role: str, sha256: str) -> dict | None:
    path = cache.model_record_path(
        run.cache_dir, sha256, prompts.version(role), extractor.backend, extractor.model
    )
    return cache.read_record(path)


def _request(role: str, document: Document, image: Path, lines, meta: dict) -> ExtractionRequest:
    return ExtractionRequest(
        sha256=document.sha256,
        role=role,
        prompt_version=prompts.version(role),
        prompt_text=prompts.text(role),
        image_path=image,
        ocr_lines=lines,
        output_schema=primary_schema() if role == "primary" else second_schema(),
        request_meta=meta,
    )


def _process(run: _Run, number: int, document: Document, calls: list[str]) -> DocumentResult:
    if document.error:
        return _failed(document, document.error)

    record = _record_exists(run, run.primary, "primary", document.sha256)
    image, quality, lines = document.path, None, None
    # With a record and no possibility of a call, the image itself is not needed.
    if not run.offline or record is None:
        try:
            prepared = prepare(document.path, run.work_dir / str(number))
        except ImageDecodeError as exc:
            return _failed(document, str(exc))
        image, quality = prepared.png_path, prepared.quality

    if record is not None:  # REQ-18: the lines that were sent, not a new OCR run
        stored = record["request_meta"]
        lines = [OcrLine.model_validate(line) for line in stored.get("ocr_lines") or []] or None
        quality = Quality.model_validate(stored["quality"])
    elif not run.offline:
        with run.ocr_lock:
            lines = ocr_image(image, document.sha256, run.ocr_engine, run.cache_dir).lines or None
    meta = {"preprocess_version": config.PREPROCESS_VERSION, "quality": quality.model_dump()}

    if record is None and not run.offline:
        calls.append(run.primary.backend)
    try:
        first = run.primary.extract(_request("primary", document, image, lines, meta))
    except ExtractionError as exc:
        return _failed(document, str(exc), quality=quality)

    meta_used = first.request_meta
    quality = Quality.model_validate(meta_used["quality"]) if "quality" in meta_used else quality
    if "ocr_lines" in meta_used:
        lines = [OcrLine.model_validate(line) for line in meta_used["ocr_lines"] or []] or None
    try:
        parsed = parse_primary(first.raw_text)
    except ParseError as exc:
        return _failed(document, str(exc), quality=quality, primary_source=_source(first))

    if not run.offline and _record_exists(run, run.second, "second", document.sha256) is None:
        calls.append(run.second.backend)
    other, other_source = None, ""
    try:
        response = run.second.extract(_request("second", document, image, None, meta))
        other, other_source = parse_second(response.raw_text), _source(response)
    except (ExtractionError, ParseError) as exc:
        # The cause is logged, not written to the CSV: a replay cannot know it (REQ-20).
        log.warning("%s: second read unavailable: %s", document.rel_path, exc)

    evidence = Evidence(
        ocr_lines=lines,
        primary=parsed,
        second=other,
        reference_date=date.fromisoformat(first.created_at[:10]),
    )
    return _judge(
        evidence, document, quality=quality, primary_source=_source(first), second_source=other_source
    )


def _safely(run: _Run, number: int, document: Document) -> tuple[DocumentResult, list[str]]:
    """One document's failure never stops the run (REQ-13)."""
    calls: list[str] = []
    try:
        return _process(run, number, document, calls), calls
    except Exception as exc:
        log.exception("%s: unexpected error", document.rel_path)
        return _failed(document, f"unexpected error ({type(exc).__name__})"), calls


def _copy_of(original: DocumentResult, document: Document) -> DocumentResult:
    """REQ-03: the original's values and findings plus DUPLICATE; no call."""
    evidence = original.evidence.model_copy(update={"duplicate_of": document.duplicate_of})
    findings = validate(evidence)
    return replace(
        original,
        rel_path=document.rel_path,
        band=assign_band(findings, evidence),
        findings=findings,
        evidence=evidence,
        duplicate_of=document.duplicate_of,
    )


def _log_line(result: DocumentResult, calls: list[str], offline: bool) -> None:
    if result.duplicate_of:
        how = f"duplicate of {result.duplicate_of}"
    elif calls:
        how = f"called {', '.join(calls)}"
    elif result.primary_source:
        how = "cache hit"
    else:
        how = "no cached response" if offline and result.quality else "no call"
    count = len(result.findings)
    log.info("%s: %s, %d finding%s, %s", result.rel_path, result.band.value, count, "" if count == 1 else "s", how)


def run_pipeline(
    input_dir: Path,
    *,
    offline: bool,
    cache_dir: Path | None = None,
    primary: Extractor | None = None,
    second: Extractor | None = None,
    ocr_engine: object | None = None,
    executor_factory: Callable = ThreadPoolExecutor,
) -> list[DocumentResult]:
    """Process every document in `input_dir`, in input order.

    With `offline`, only the replay backends are used and any extractor passed in is ignored.
    Raises NotADirectoryError if the input folder is missing.
    """
    documents = list_documents(input_dir)
    cache_dir = Path(config.CACHE_DIR if cache_dir is None else cache_dir)
    if offline or primary is None:
        primary = get_extractor("primary", offline=offline, cache_dir=cache_dir)
    if offline or second is None:
        second = get_extractor("second", offline=offline, cache_dir=cache_dir)

    with tempfile.TemporaryDirectory(prefix="tallyproof-", ignore_cleanup_errors=True) as work:
        run = _Run(
            offline=offline,
            cache_dir=cache_dir,
            work_dir=Path(work),
            primary=primary,
            second=second,
            ocr_engine=ocr_engine if ocr_engine is not None else RapidOcrEngine(),
            ocr_lock=threading.Lock(),
        )
        originals = [(number, d) for number, d in enumerate(documents) if d.duplicate_of is None]
        with executor_factory(max_workers=config.PARALLELISM) as pool:
            done = list(pool.map(lambda pair: _safely(run, *pair), originals))

    by_name = {result.rel_path: (result, calls) for result, calls in done}
    results = []
    for document in documents:
        if document.duplicate_of is None:
            result, calls = by_name[document.rel_path]
        else:
            result, calls = _copy_of(by_name[document.duplicate_of][0], document), []
        _log_line(result, calls, offline)
        results.append(result)
    return results
