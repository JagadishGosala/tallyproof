"""OCR lines, engine factory, failure handling and the OCR cache (REQ-07, REQ-08; Rev-36, Rev-39).

Gate: AC-06, AC-07 (OCR part). The real engine is not run here (see tests/live).
"""

import json
from importlib import metadata
from types import SimpleNamespace

import numpy as np
import pytest

from builders import SHA256, FakeOcr, FakeRunner, case, claude_envelope, extraction_request, ocr_item, primary_json, save_image
from tallyproof import cache, config
from tallyproof.extractors.claude_code import ClaudeCodeExtractor
from tallyproof.ocr import RapidOcrEngine, ocr_image, run_ocr
from tallyproof.validate import validate


@pytest.fixture
def png(tmp_path):
    return save_image(tmp_path, "page.png", "receipt", (120, 80))


def test_sorted_filtered_and_numbered(png):
    """AC-06: top to bottom, ties left to right, score below 0.50 dropped."""
    engine = FakeOcr([
        ocr_item("third", 300),
        ocr_item("dropped", 5, score=0.3),
        ocr_item("second-right", 100, left=200),
        ocr_item("first", 20, score=config.OCR_MIN_LINE_SCORE),
        ocr_item("second-left", 100, left=10),
    ])
    result = run_ocr(png, engine)
    assert result.available
    assert [(line.id, line.text) for line in result.lines] == [
        ("L01", "first"), ("L02", "second-left"), ("L03", "second-right"), ("L04", "third"),
    ]
    first = result.lines[0]
    assert (first.score, first.box) == (0.50, ((10.0, 20.0), (110.0, 20.0), (110.0, 35.0), (10.0, 35.0)))


def test_numbering_width(png):
    """AC-06: 105 kept lines are L001 … L105."""
    result = run_ocr(png, FakeOcr([ocr_item(str(i), i * 20) for i in range(105)]))
    assert (result.lines[0].id, result.lines[-1].id, len(result.lines)) == ("L001", "L105", 105)


def test_engine_gets_a_bgr_array(tmp_path):
    from PIL import Image

    Image.new("RGB", (4, 3), (10, 20, 30)).save(tmp_path / "c.png")
    engine = FakeOcr([ocr_item("x", 1)])
    run_ocr(tmp_path / "c.png", engine)
    array = engine.calls[0]
    assert array.shape == (3, 4, 3) and array[0, 0].tolist() == [30, 20, 10]


@pytest.mark.parametrize(
    "engine",
    [FakeOcr(error=RuntimeError("engine failed")), FakeOcr([]), FakeOcr([ocr_item("faint", 1, score=0.1)])],
    ids=["raises", "empty", "all-below-score"],
)
def test_no_ocr(png, tmp_path, engine):
    """AC-07 (OCR part): unavailable, OCR_UNAVAILABLE, and the primary request says so."""
    result = run_ocr(png, engine)
    assert not result.available and result.lines == []

    evidence = case("clean_exclusive").model_copy(update={"ocr_lines": result.lines or None})
    assert "OCR_UNAVAILABLE" in [f.code for f in validate(evidence)]

    runner = FakeRunner(claude_envelope(json.loads(primary_json(evidence))))
    request = extraction_request(tmp_path, ocr_lines=result.lines or None)
    ClaudeCodeExtractor(runner=runner, environ={}).extract(request)
    assert "No OCR lines are available." in runner.calls[0]["input"]


class FakeRapidOCR:
    seen = None

    def __init__(self, params):
        FakeRapidOCR.seen = params

    def __call__(self, array):
        return SimpleNamespace(
            boxes=np.array([[[1, 2], [3, 2], [3, 4], [1, 4]]], dtype=np.float32),
            txts=("TOTAL",),
            scores=(0.9,),
        )


def test_factory_passes_thread_settings():
    """AC-06 / Rev-36."""
    engine = RapidOcrEngine(rapidocr_cls=FakeRapidOCR)
    items = engine(np.zeros((5, 5, 3), np.uint8))
    assert FakeRapidOCR.seen["EngineConfig.onnxruntime.intra_op_num_threads"] == config.OCR_THREADS == 6
    assert FakeRapidOCR.seen["EngineConfig.onnxruntime.inter_op_num_threads"] == 1
    assert items == [([[1.0, 2.0], [3.0, 2.0], [3.0, 4.0], [1.0, 4.0]], "TOTAL", 0.9)]


def test_engine_is_created_once_and_only_when_used():
    created = []

    class Counting(FakeRapidOCR):
        def __init__(self, params):
            created.append(1)

    engine = RapidOcrEngine(rapidocr_cls=Counting)
    assert created == []
    engine(np.zeros((5, 5, 3), np.uint8))
    engine(np.zeros((5, 5, 3), np.uint8))
    assert created == [1]


def test_blank_result_from_rapidocr():
    class Blank(FakeRapidOCR):
        def __call__(self, array):
            return SimpleNamespace(boxes=None, txts=None, scores=None)

    assert RapidOcrEngine(rapidocr_cls=Blank)(np.zeros((5, 5, 3), np.uint8)) == []


def test_engine_version_is_the_package_version():
    """Rev-39."""
    assert RapidOcrEngine().version == metadata.version("rapidocr")


def test_ocr_is_cached(png, tmp_path):
    """Rev-39 / Rev-43: record keyed by sha256, engine version and the constants hash; no second run."""
    cache_dir = tmp_path / "c"
    first = ocr_image(png, SHA256, FakeOcr([ocr_item("TOTAL 1.00", 5)]), cache_dir)
    path = cache.ocr_record_path(cache_dir, SHA256, "9.9.9", cache.ocr_preprocessing())
    assert list(cache_dir.iterdir()) == [path]
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["preprocessing"]["CROP_DARK_DELTA"] == 60 and record["preprocessing"]["PREPROCESS_VERSION"]

    again = ocr_image(png, SHA256, FakeOcr(error=AssertionError("must not run")), cache_dir)
    assert again == first and again.available


def test_changed_constant_runs_ocr_again(png, tmp_path, monkeypatch):
    ocr_image(png, SHA256, FakeOcr([ocr_item("old", 5)]), tmp_path / "c")
    monkeypatch.setattr(config, "CROP_DARK_DELTA", 61)
    assert ocr_image(png, SHA256, FakeOcr([ocr_item("new", 5)]), tmp_path / "c").lines[0].text == "new"


def test_empty_result_is_cached_but_errors_are_not(png, tmp_path):
    """Rev-39 / REQ-17."""
    cache_dir = tmp_path / "c"
    failed = ocr_image(png, SHA256, FakeOcr(error=RuntimeError("boom")), cache_dir)
    assert not failed.available and not list(cache_dir.glob("*"))
    assert not ocr_image(png, SHA256, FakeOcr([]), cache_dir).available
    assert len(list(cache_dir.glob("*.json"))) == 1
    assert not ocr_image(png, SHA256, FakeOcr(error=AssertionError("must not run")), cache_dir).available
