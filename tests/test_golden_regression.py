"""The golden set replayed from the committed cache/ (REQ-44, REQ-47, REQ-48; SPEC §9).

Offline only: no model is called and no OCR runs.
Gates: AC-43, AC-46 (golden part), AC-47.
"""

import csv
from dataclasses import replace

import pytest

from tallyproof import config
from tallyproof.evaluation.golden import key_values_right, load_golden_set, score
from tallyproof.evaluation.planted import tally
from tallyproof.models import Band
from tallyproof.output import write_csvs
from tallyproof.pipeline import run_pipeline

_VALUE_COLUMNS = (
    "vendor", "date", "currency", "subtotal", "discount", "service_charge", "tax", "rounding", "total",
)


@pytest.fixture(scope="module")
def golden_results():
    """(golden file, result) pairs, from the cache alone."""
    golden = load_golden_set(config.GOLDEN_DIR)
    assert golden, "no golden files"
    by_name = {r.rel_path: r for r in run_pipeline(config.SAMPLES_DIR, offline=True, cache_dir=config.CACHE_DIR)}
    pairs = [(doc, by_name[doc.file]) for doc in golden]
    # Without this, a missing cache record would make every assertion below pass on nothing.
    missing = [doc.file for doc, r in pairs if r.evidence is None or r.evidence.primary is None]
    assert not missing, f"no cached primary read: {missing}"
    return pairs


def test_every_high_golden_receipt_has_the_key_values_right(golden_results):
    """AC-43 (a)."""
    high = [(doc, result) for doc, result in golden_results if result.band == Band.HIGH]
    wrong = [doc.file for doc, result in high if not key_values_right(score(doc, result))]
    precision = 1.0 if not high else (len(high) - len(wrong)) / len(high)
    assert precision >= config.HIGH_MIN_PRECISION, f"HIGH with a wrong key value: {wrong}"


def test_clean_golden_receipts_are_rarely_flagged(golden_results):
    """AC-43 (b). Clean: the extraction has vendor, date and total right, whatever its band."""
    clean = [
        (doc, result) for doc, result in golden_results
        if key_values_right(score(doc, replace(result, band=Band.MEDIUM)))
    ]
    flagged = [doc.file for doc, result in clean if result.band in (Band.LOW, Band.FAILED)]
    assert len(flagged) <= config.MAX_CLEAN_FALSE_FLAGS, flagged


def test_planted_errors_on_golden_receipts(golden_results):
    """AC-46, golden part: the same rates as on the built layouts."""
    counts = tally([result.evidence for _, result in golden_results])
    for name, (measure, minimum) in {
        **{name: ("detected", rate) for name, rate in config.PLANTED_MIN_DETECTION.items() if name != "P5"},
        "P5": ("flagged", config.PLANTED_MIN_DETECTION["P5"]),
    }.items():
        count = counts[name]
        assert count.applicable + count.not_applicable == len(golden_results), name
        assert count.applicable > 0, f"{name} applies to no golden receipt"
        assert getattr(count, measure) / count.applicable >= minimum, (name, count)


def test_synthetic_images_give_no_values(tmp_path):
    """AC-47."""
    results = run_pipeline(config.SYNTHETIC_DIR, offline=True, cache_dir=config.CACHE_DIR)
    assert sorted(r.rel_path for r in results) == ["blank.png", "noise.png"]
    for result in results:
        assert not any("no cached response" in f.message for f in result.findings), result.rel_path
        assert result.band in (Band.FAILED, Band.LOW), result.rel_path

    receipts, lines = write_csvs(results, tmp_path)
    with receipts.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            assert [row[column] for column in _VALUE_COLUMNS] == [""] * len(_VALUE_COLUMNS), row["file"]
    with lines.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.DictReader(stream)) == []
