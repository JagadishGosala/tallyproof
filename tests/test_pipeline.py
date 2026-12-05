"""End-to-end pipeline with replay and fake backends (REQ-01–REQ-03, REQ-08–REQ-22, REQ-32, REQ-36–REQ-37).

Gate: AC-01, AC-02, AC-05, AC-07, AC-08, AC-11, AC-12, AC-15–AC-19, AC-55. No network, no `claude`.
"""

import csv
import io
import json
import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from builders import (
    E2E_CREATED_AT, FakeBackend, FakeOcr, FakeRunner, case, claude_envelope, e2e_answers, e2e_folder,
    e2e_ocr_items, primary_json, second_json, sha256_of,
)
from tallyproof import cache, config, prompts
from tallyproof.extractors import get_extractor
from tallyproof.extractors.base import ExtractionError
from tallyproof.extractors.cached import CachedExtractor
from tallyproof.extractors.claude_code import ClaudeCodeExtractor
from tallyproof.extractors.gemini import GeminiExtractor
from tallyproof.output import write_csvs
from tallyproof.pipeline import run_pipeline

NAMES = ["a.png", "b.png", "c.png", "corrupt.png", "dup_of_a.png", "scan.pdf"]


@pytest.fixture
def env(tmp_path):
    folder, cache_dir = e2e_folder(tmp_path)
    return folder, cache_dir, tmp_path


class MustNotRun(FakeBackend):
    def extract(self, request):
        pytest.fail("no model call may be made")


def offline(folder, cache_dir, **kwargs):
    kwargs.setdefault("ocr_engine", FakeOcr(error=AssertionError("OCR must not run")))
    return run_pipeline(folder, offline=True, cache_dir=cache_dir, **kwargs)


def live(folder, cache_dir, *, primary=None, second=None, ocr=None, **kwargs):
    answers = e2e_answers(folder)
    primary = primary or FakeBackend("primary", answers)
    second = second or FakeBackend("second", answers)
    results = run_pipeline(
        folder,
        offline=False,
        cache_dir=cache_dir,
        primary=CachedExtractor(primary, cache_dir),
        second=CachedExtractor(second, cache_dir),
        ocr_engine=ocr or FakeOcr(e2e_ocr_items()),
        **kwargs,
    )
    return results, primary, second


def by_name(results):
    return {r.rel_path: r for r in results}


def csv_bytes(results, folder):
    return [path.read_bytes() for path in write_csvs(results, folder)]


def rows(results, folder, which=0):
    path = write_csvs(results, folder)[which]
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline="")))


def test_offline_rows(env, caplog):
    """AC-01, AC-05, AC-17: six rows; PDF, corrupt and uncached files are FAILED with the cause."""
    folder, cache_dir, tmp = env
    with caplog.at_level(logging.INFO, logger="tallyproof"):
        results = offline(folder, cache_dir)
    assert sorted(by_name(results)) == NAMES
    table = {r["file"]: r for r in rows(results, tmp / "out")}
    assert sorted(table) == NAMES
    assert sum("notes.txt" in record.getMessage() for record in caplog.records) == 1
    assert "PDF files are not supported" in table["scan.pdf"]["review_reasons"]
    assert "could not be opened as an image" in table["corrupt.png"]["review_reasons"]
    assert "no cached response for this image" in table["c.png"]["review_reasons"]
    for name in ("scan.pdf", "corrupt.png", "c.png"):
        assert table[name]["band"] == "FAILED" and table[name]["total"] == ""
    expected = case("clean_inclusive").primary
    assert (table["b.png"]["vendor"], table["b.png"]["subtotal"], table["b.png"]["tax"], table["b.png"]["total"]) == (
        expected.vendor.text, "12.00", "0.72", "12.72")
    assert (table["b.png"]["band"], table["b.png"]["date"], table["b.png"]["currency"]) == (
        "HIGH", "2018-04-12", "MYR")
    assert table["a.png"]["primary_source"] == "claude-code-claude-sonnet-5/primary-v2"
    assert table["a.png"]["second_source"] == "gemini-gemini-served/second-v2"
    assert table["a.png"]["content_size"] == "400x600"


def test_duplicate(env):
    """AC-02: same values and sha256, DUPLICATE, LOW, no line items."""
    folder, cache_dir, tmp = env
    results = offline(folder, cache_dir)
    table = {r["file"]: r for r in rows(results, tmp / "out")}
    original, copy = table["a.png"], table["dup_of_a.png"]
    assert (copy["duplicate_of"], copy["band"], copy["finding_codes"]) == ("a.png", "LOW", "DUPLICATE")
    assert original["band"] == "HIGH" and original["duplicate_of"] == ""
    for column in ("vendor", "date", "currency", "subtotal", "tax", "total", "sha256", "primary_source",
                   "second_source", "line_item_count"):
        assert copy[column] == original[column], column
    lines = rows(results, tmp / "out", which=1)
    assert "dup_of_a.png" not in {r["file"] for r in lines}
    assert sum(r["file"] == "a.png" for r in lines) == 2


def test_duplicate_gets_no_model_call_and_corrupt_none_either(env):
    """AC-02, AC-05: one primary call for the pair; corrupt and PDF are never sent."""
    folder, _, tmp = env
    _, primary, second = live(folder, tmp / "empty-cache")
    sent = [r.sha256 for r in primary.requests]
    assert sorted(sent) == sorted(sha256_of(folder / n) for n in ("a.png", "b.png", "c.png"))
    assert sorted(r.sha256 for r in second.requests) == sorted(sent)


def test_duplicate_of_a_failed_document_is_failed(env):
    folder, cache_dir, _ = env
    (folder / "zz.pdf").write_bytes((folder / "scan.pdf").read_bytes())
    copy = by_name(offline(folder, cache_dir))["zz.pdf"]
    assert copy.band == "FAILED" and copy.duplicate_of == "scan.pdf"
    assert [f.code for f in copy.findings] == ["EXTRACTION_FAILED", "DUPLICATE"]


def test_requests(env):
    """AC-08: the primary gets the PNG and numbered lines; the second read gets neither text nor values."""
    folder, _, tmp = env
    answers = {k: "clean_inclusive" for k in e2e_answers(folder)}
    primary, second = FakeBackend("primary", answers), FakeBackend("second", answers)
    seen = {}

    class Spy(FakeBackend):
        def extract(self, request):
            seen[request.sha256] = request.image_path.read_bytes()[:8]
            return primary.extract(request)

    live(folder, tmp / "c", primary=Spy("primary", answers), second=second,
         ocr=FakeOcr(e2e_ocr_items("clean_inclusive")))
    first = next(r for r in primary.requests if r.sha256 == sha256_of(folder / "a.png"))
    assert first.image_path.suffix == ".png" and seen[first.sha256].startswith(b"\x89PNG")
    assert [(line.id, line.text) for line in first.ocr_lines][0] == ("L01", "MYDIN MART")
    assert (first.prompt_version, first.prompt_text) == (prompts.version("primary"), prompts.text("primary"))
    assert first.request_meta["preprocess_version"] == config.PREPROCESS_VERSION
    assert set(first.request_meta["quality"]) == {"content_width", "content_height", "sharpness", "contrast"}
    for request in second.requests:
        assert request.ocr_lines is None and request.prompt_text == prompts.text("second")
        for value in ("MYDIN MART", "12/04/2018", "12.72"):
            assert value not in request.prompt_text


def test_reference_date_comes_from_the_record(env):
    """REQ-28: never today. The same receipt is in the future for an old record date."""
    folder, cache_dir, _ = env
    sha = sha256_of(folder / "a.png")
    path = cache.model_record_path(cache_dir, sha, prompts.version("primary"), "claude-code", "sonnet")
    record = cache.read_record(path)
    record["created_at"] = "2018-01-01T00:00:00+00:00"
    cache.write_record(path, record)
    result = by_name(offline(folder, cache_dir))["a.png"]
    assert result.evidence.reference_date.isoformat() == "2018-01-01"
    assert [f.code for f in result.findings] == ["DATE_IN_FUTURE"]
    assert by_name(offline(folder, cache_dir))["b.png"].evidence.reference_date.isoformat() == E2E_CREATED_AT[:10]


@pytest.mark.parametrize(
    "ocr", [FakeOcr(error=RuntimeError("engine failed")), FakeOcr([])], ids=["raises", "empty"]
)
def test_without_ocr(env, ocr):
    """AC-07 (pipeline part)."""
    folder, _, tmp = env
    results, primary, _ = live(folder, tmp / "c", ocr=ocr)
    assert all(r.ocr_lines is None for r in primary.requests)
    assert "OCR_UNAVAILABLE" in [f.code for f in by_name(results)["a.png"].findings]


class RecordingExecutor(ThreadPoolExecutor):
    seen: list = []

    def __init__(self, max_workers):
        RecordingExecutor.seen.append(max_workers)
        super().__init__(max_workers=max_workers)


def test_worker_pool(env):
    """AC-11."""
    folder, cache_dir, _ = env
    RecordingExecutor.seen = []
    offline(folder, cache_dir, executor_factory=RecordingExecutor)
    assert RecordingExecutor.seen == [config.PARALLELISM] == [2]


@pytest.mark.parametrize(
    ("runner", "message"),
    [
        (FakeRunner("", returncode=1), "exited with code 1"),
        (FakeRunner(error=subprocess.TimeoutExpired("claude", 180)), "timed out after 180 s"),
        (FakeRunner("not json"), "invalid output"),
    ],
)
def test_primary_failures(env, runner, message):
    """AC-12: each document is FAILED with the cause, and both files are written."""
    folder, _, tmp = env
    results, _, _ = live(folder, tmp / "c", primary=ClaudeCodeExtractor(runner=runner, environ={}))
    table = {r["file"]: r for r in rows(results, tmp / "out")}
    for name in ("a.png", "b.png", "c.png"):
        assert table[name]["band"] == "FAILED" and message in table[name]["review_reasons"], name
        assert table[name]["primary_source"] == "" and table[name]["content_size"] != ""
    assert (tmp / "out" / "line_items.csv").exists()


def test_unexpected_error_in_one_document_does_not_stop_the_run(env):
    """REQ-13."""
    folder, _, tmp = env
    answers = e2e_answers(folder)
    del answers[sha256_of(folder / "b.png")]  # the fake raises KeyError for b.png only
    results, _, _ = live(folder, tmp / "c", primary=FakeBackend("primary", answers))
    failed = by_name(results)["b.png"]
    assert failed.band == "FAILED"
    assert failed.findings[0].message == "Extraction failed: unexpected error (KeyError)."
    assert by_name(results)["a.png"].band == "HIGH"


@pytest.mark.parametrize(
    "error", [ExtractionError("unavailable", "no GEMINI_API_KEY"), ExtractionError("rate_limited", "HTTP 429")]
)
def test_second_read_failure_continues(env, error):
    """REQ-15; the message does not depend on the cause, so offline replays give the same bytes."""
    folder, _, tmp = env
    cache_dir = tmp / "c"
    results, _, _ = live(folder, cache_dir, second=FakeBackend("second", e2e_answers(folder), error=error))
    result = by_name(results)["a.png"]
    assert result.band == "MEDIUM" and result.second_source == ""
    assert [f.code for f in result.findings] == ["SECOND_READ_UNAVAILABLE"]
    assert csv_bytes(results, tmp / "live") == csv_bytes(offline(folder, cache_dir), tmp / "off")


def test_second_read_missing_offline(env):
    """REQ-19."""
    folder, cache_dir, _ = env
    next(cache_dir.glob(f"{sha256_of(folder / 'a.png')}__second-*")).unlink()
    result = by_name(offline(folder, cache_dir))["a.png"]
    assert [f.code for f in result.findings] == ["SECOND_READ_UNAVAILABLE"]


def test_invalid_cached_response_is_a_failed_row(env):
    """AC-31: an invalid primary response → EXTRACTION_FAILED."""
    folder, cache_dir, _ = env
    path = next(cache_dir.glob(f"{sha256_of(folder / 'a.png')}__primary-*"))
    record = cache.read_record(path)
    record["raw_text"] = "not json"
    cache.write_record(path, record)
    result = by_name(offline(folder, cache_dir))["a.png"]
    assert [f.code for f in result.findings] == ["EXTRACTION_FAILED"]
    assert "invalid output" in result.findings[0].message


def test_api_key_stays_out_of_cache_and_outputs(env, caplog):
    """AC-15: records have every key and the served model; the key appears nowhere."""
    folder, _, tmp = env
    cache_dir = tmp / "c"
    evidence = case("clean_exclusive")

    class Client:
        def __init__(self):
            self.models = self

        def generate_content(self, **kwargs):
            return type("R", (), {"text": second_json(evidence), "model_version": "gemini-other"})()

    with caplog.at_level(logging.DEBUG):
        results = run_pipeline(
            folder,
            offline=False,
            cache_dir=cache_dir,
            primary=CachedExtractor(
                ClaudeCodeExtractor(
                    runner=FakeRunner(claude_envelope(json.loads(primary_json(evidence)))),
                    environ={"GEMINI_API_KEY": "test-key-123"},
                ),
                cache_dir,
            ),
            second=CachedExtractor(
                GeminiExtractor(client_factory=lambda k, t: Client(), environ={"GEMINI_API_KEY": "test-key-123"}),
                cache_dir,
            ),
            ocr_engine=FakeOcr(e2e_ocr_items()),
        )
        files = write_csvs(results, tmp / "out")
    sha = sha256_of(folder / "a.png")
    record = json.loads((cache_dir / f"{sha}__primary-v2__claude-code-sonnet.json").read_text(encoding="utf-8"))
    assert set(record) == {"format", "sha256", "role", "prompt_version", "backend", "model", "created_at",
                           "request_meta", "raw_text"}
    assert record["request_meta"]["served_model"] == "claude-sonnet-5"
    assert record["request_meta"]["ocr_lines"][0]["text"] == "SANYU STATIONERY SHOP"
    second = next(cache_dir.glob(f"{sha}__second-*"))
    assert json.loads(second.read_text(encoding="utf-8"))["request_meta"]["served_model"] == "gemini-other"
    everything = "".join(p.read_text(encoding="utf-8-sig") for p in [*cache_dir.iterdir(), *files])
    assert "test-key-123" not in everything + caplog.text


def test_second_live_run_makes_no_call(env):
    """AC-16."""
    folder, cache_dir, tmp = env
    first, _, _ = live(folder, cache_dir)
    answers = e2e_answers(folder)
    again, _, _ = live(
        folder, cache_dir,
        primary=MustNotRun("primary", answers), second=MustNotRun("second", answers),
        ocr=FakeOcr(error=AssertionError("OCR must not run")),
    )
    assert csv_bytes(first, tmp / "1") == csv_bytes(again, tmp / "2")


def test_identical_bytes_offline_and_live(env):
    """AC-18: two offline runs and a live run over a full cache give the same files."""
    folder, cache_dir, tmp = env
    live(folder, cache_dir)  # fills in c.png, so every non-duplicate image has a primary record
    first = csv_bytes(offline(folder, cache_dir), tmp / "1")
    second = csv_bytes(offline(folder, cache_dir), tmp / "2")
    third, _, _ = live(folder, cache_dir, primary=MustNotRun("primary", {}), second=MustNotRun("second", {}))
    assert first == second == csv_bytes(third, tmp / "3")


def test_new_prompt_version(env, monkeypatch):
    """AC-19: a bumped version misses the records offline; a live run writes new keys."""
    folder, cache_dir, tmp = env
    old_text = prompts.text("primary")
    monkeypatch.setitem(prompts.CURRENT, "primary", 3)
    monkeypatch.setattr(prompts, "text", lambda name: old_text)
    results = offline(folder, cache_dir)
    assert {r.band for r in results if not r.duplicate_of} == {"FAILED"}
    results, _, _ = live(folder, cache_dir)
    assert list(cache_dir.glob("*__primary-v3__claude-code-sonnet.json"))
    assert by_name(results)["a.png"].primary_source == "claude-code-claude-sonnet-5/primary-v3"


def test_cached_ocr_is_reused(env, monkeypatch):
    """AC-55 (pipeline part)."""
    folder, _, tmp = env
    cache_dir = tmp / "c"
    live(folder, cache_dir, ocr=FakeOcr(e2e_ocr_items()))
    assert len(list(cache_dir.glob("*__ocr-9.9.9-*.json"))) == 3
    old_text = prompts.text("primary")
    monkeypatch.setitem(prompts.CURRENT, "primary", 3)
    monkeypatch.setattr(prompts, "text", lambda name: old_text)
    forbidden = FakeOcr(error=AssertionError("OCR must not run"))
    _, primary, _ = live(folder, cache_dir, ocr=forbidden)
    assert primary.requests and all(r.ocr_lines[0].text == "SANYU STATIONERY SHOP" for r in primary.requests)
    assert forbidden.calls == []
    offline(folder, cache_dir, ocr_engine=forbidden)
    assert forbidden.calls == []


def test_offline_uses_replay_backends_only(env, monkeypatch):
    """REQ-19: offline never builds or calls a live backend, even if one is passed in."""
    folder, cache_dir, _ = env
    monkeypatch.setattr(
        "tallyproof.extractors._live", lambda backend: pytest.fail("a live backend was built")
    )
    answers = e2e_answers(folder)
    results = offline(folder, cache_dir, primary=MustNotRun("primary", answers),
                      second=MustNotRun("second", answers))
    assert by_name(results)["a.png"].band == "HIGH"


def test_default_backends_are_cache_first(env):
    """The pipeline's own extractors replay cached records without calling anything."""
    folder, cache_dir, _ = env
    live(folder, cache_dir)  # every image cached
    results = run_pipeline(folder, offline=False, cache_dir=cache_dir,
                           ocr_engine=FakeOcr(error=AssertionError("OCR must not run")))
    assert by_name(results)["a.png"].band == "HIGH"
    assert isinstance(get_extractor("primary", offline=False, cache_dir=cache_dir), CachedExtractor)
