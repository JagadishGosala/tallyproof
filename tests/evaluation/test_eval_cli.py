"""`tallyproof eval` on a builder-made mini set (REQ-42, REQ-45, REQ-46, REQ-48, REQ-49). Gate: AC-41, AC-45."""

import hashlib
import re

import pytest

from builders import (
    E2E_CASES, FakeBackend, FakeOcr, e2e_folder, e2e_ocr_items, golden, golden_for, sha256_of,
)
from tallyproof import config
from tallyproof.cli import main
from tallyproof.evaluation.synthetic import write_synthetic

HEADINGS = [
    "## 1. How to read this",
    "## 2. Per-band precision on key values",
    "## 3. Per-field accuracy",
    "## 4. HIGH rows outside the golden set",
    "## 5. Planted errors",
    "## 6. Do bands separate right from wrong?",
    "## 7. Naive baseline and false flags",
    "## 8. Synthetic blank and noise images",
    "## 9. Disclosure",
]


@pytest.fixture
def mini(tmp_path, monkeypatch):
    """Samples: the e2e folder; golden files for a, b and c; records for a and b only."""
    samples, cache_dir = e2e_folder(tmp_path)
    golden_dir, synthetic = tmp_path / "golden", tmp_path / "synthetic"
    golden_dir.mkdir()
    for name, layout in E2E_CASES.items():
        (golden_dir / f"{name[0]}.json").write_text(golden_for(layout, name), encoding="utf-8")
    write_synthetic(synthetic)
    monkeypatch.setattr(config, "SAMPLES_DIR", samples)
    monkeypatch.setattr(config, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(config, "GOLDEN_DIR", golden_dir)
    monkeypatch.setattr(config, "SYNTHETIC_DIR", synthetic)
    monkeypatch.setattr(config, "EVAL_LIVE_DIR", tmp_path / "eval-live")
    return tmp_path


def report(tmp_path, *flags, out="out"):
    assert main(["eval", "--out", str(tmp_path / out), *flags]) == 0
    return (tmp_path / out / "report.md").read_text(encoding="utf-8")


def section(text, number):
    start = text.index(HEADINGS[number - 1])
    end = text.index(HEADINGS[number]) if number < len(HEADINGS) else len(text)
    return text[start:end]


def test_sections_in_order(mini, capsys):
    """AC-41."""
    text = report(mini)
    positions = [text.index(h) for h in HEADINGS]
    assert positions == sorted(positions)
    assert [line for line in text.splitlines() if line.startswith("## ")] == HEADINGS
    assert capsys.readouterr().out.strip().endswith("report.md")


def test_how_to_read_and_band_precision(mini):
    text = report(mini)
    assert "The golden set is 3 receipts, and HIGH covers vendor, date and total only, not line items." in section(text, 1)
    bands = section(text, 2)
    assert "| HIGH | 2 | 2/2 (100 %), 95% lower bound 34.2 % |" in bands
    assert "| FAILED | 1 | 0/1 (0 %), 95% lower bound 0.0 % |" in bands
    assert "| MEDIUM | 0 | 0/0 (not measured) |" in bands and "| LOW | 0 | 0/0 (not measured) |" in bands
    assert "HIGH is measured on n = 2 golden receipts; treat it as an early signal, not a rate." in bands


def test_field_accuracy(mini):
    fields = section(report(mini), 3)
    for name in ("vendor", "date", "total"):
        assert f"| {name} | 3 | 2/3 (66.7 %), 95% lower bound 20.8 % |" in fields
    assert "| line_items | 3 |" in fields


def test_high_rows_outside_the_golden_set(mini):
    assert "None." in section(report(mini), 4)
    (config.GOLDEN_DIR / "b.json").unlink()
    outside = section(report(mini, out="out2"), 4)
    assert "- b.png: not measured" in outside and "a.png" not in outside


def test_planted_table(mini):
    planted = section(report(mini), 5)
    assert "| Mutation | What changes | Applicable | Detected | Flagged | Not applicable |" in planted
    assert "| P1 | one digit of the total changed | 2 | 2 | 2 | 1 |" in planted
    assert len(re.findall(r"^\| P[1-6] \|", planted, re.M)) == 6
    assert "| P6 | same digit of the total changed in both reads | 2 | 2 | 2 | 1 |" in planted
    assert "P6 changes the second read in the same way" in planted


def test_baseline_and_false_flags(mini):
    """REQ-49: naive flags next to TallyProof's, over the clean golden receipts."""
    text = section(report(mini), 7)
    assert "Clean golden receipts (vendor, date and total read correctly): 2 of 3." in text
    assert "The naive check (line amounts = subtotal) would flag 1 of 2." in text  # b: lines include tax
    assert "TallyProof puts 0 of 2 in LOW or FAILED (false flags)." in text


def test_synthetic_without_records_is_not_measured(mini):
    synthetic = section(report(mini), 8)
    for name in ("blank.png", "noise.png"):
        assert f"- {name}: not measured (no cached response)" in synthetic


def test_disclosure(mini):
    assert (
        "Parsing and grounding rules were changed (Rev-52, Rev-55–58, Rev-60, Rev-62–64) after inspecting "
        "results on these same 6 images, including the 3 golden receipts. These figures are not a blind test; "
        "a fresh labelled set is needed for an unbiased estimate."
    ) in section(report(mini), 9)


def test_report_is_deterministic(mini):
    assert report(mini, out="one") == report(mini, out="two")


@pytest.mark.parametrize(
    ("text", "named"),
    [(golden(total=12.5), "total"), (golden(file="missing.png"), "missing.png")],
)
def test_invalid_golden_file_exits_one(mini, capsys, text, named):
    """§10: eval exits 1 if a golden file is invalid."""
    (config.GOLDEN_DIR / "zz.json").write_text(text, encoding="utf-8")
    assert main(["eval", "--out", str(mini / "out")]) == 1
    assert named in capsys.readouterr().err
    assert not (mini / "out" / "report.md").exists()


def digest(folder):
    h = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        h.update(path.name.encode())
        h.update(path.read_bytes() if path.is_file() else b"")
    return h.hexdigest()


def test_live_writes_its_own_cache(mini, monkeypatch, capsys):
    """AC-45: every image is read again; CACHE_DIR and the committed report folder are untouched."""
    committed = mini / "docs-eval"
    committed.mkdir()
    (committed / "report.md").write_text("committed report", encoding="utf-8")
    monkeypatch.setattr(config, "EVAL_REPORT_DIR", committed)
    answers = {sha256_of(config.SAMPLES_DIR / name): layout for name, layout in E2E_CASES.items()}
    answers |= {sha256_of(config.SYNTHETIC_DIR / name): "blank_page" for name in ("blank.png", "noise.png")}
    primary, second = FakeBackend("primary", answers), FakeBackend("second", answers)
    monkeypatch.setattr("tallyproof.extractors._live", lambda backend: primary if backend == "claude-code" else second)
    monkeypatch.setattr("tallyproof.pipeline.RapidOcrEngine", lambda: FakeOcr(e2e_ocr_items()))
    before, committed_before = digest(config.CACHE_DIR), digest(committed)

    assert main(["eval", "--live"]) == 0

    (run,) = (mini / "eval-live").glob("live-*")
    text = (run / "report.md").read_text(encoding="utf-8")
    assert capsys.readouterr().out.strip().endswith(f"{run.name}/report.md")
    assert digest(committed) == committed_before
    assert digest(config.CACHE_DIR) == before
    assert sorted(r.sha256 for r in primary.requests) == sorted(answers)
    assert sorted(r.sha256 for r in second.requests) == sorted(answers)
    assert re.fullmatch(r"live-\d{8}T\d{6}Z", run.name)
    assert len(list((run / "cache").glob("*__primary-*"))) == len(answers)
    assert run.name in section(text, 1)
    synthetic = section(text, 8)
    for name in ("blank.png", "noise.png"):
        assert f"- {name}: FAILED, every value cell empty" in synthetic


# --- Report fixes (Rev-66) ---


def test_correct_receipts_sent_to_review(mini):
    """The comparison with the naive check counts MEDIUM too."""
    text = section(report(mini), 7)
    assert "TallyProof sends 0 of 2 to review (MEDIUM or worse)." in text
    sha = sha256_of(config.SAMPLES_DIR / "b.png")
    next(config.CACHE_DIR.glob(f"{sha}__second-*")).unlink()  # b becomes MEDIUM
    text = section(report(mini, out="out2"), 7)
    assert "TallyProof sends 1 of 2 to review (MEDIUM or worse)." in text
    assert "TallyProof puts 0 of 2 in LOW or FAILED (false flags)." in text


def test_bands_separate_section(mini):
    """Every HIGH receipt of the cache is mutated; the figures carry Wilson bounds."""
    text = section(report(mini), 6)
    assert "2 receipts are HIGH on the cache" in text
    assert (
        "| Mutation | Changes the total | Applicable | Stay HIGH | To MEDIUM | To LOW | To FAILED "
        "| Dropped from HIGH |"
    ) in text
    all_dropped = "2/2 (100 %), 95% lower bound 34.2 %"
    assert f"| P1 | yes | 2 | 0 | 0 | 2 | 0 | {all_dropped} |" in text
    assert len(re.findall(r"^\| P[1-6] \|", text, re.M)) == 6
    assert "| P3 | no |" in text and "| P5 | no |" in text
    assert f"| P6 | yes | 2 | 0 | 0 | 2 | 0 | {all_dropped} |" in text
    assert (
        "Total changed in the primary read only (P1, P2, P4): 6/6 (100 %), 95% lower bound 61.0 % dropped from HIGH."
    ) in text
    assert (
        f"Same wrong total in both reads (P6): {all_dropped} dropped from HIGH; 0 stay HIGH. "
        "Only grounding and arithmetic can catch this."
    ) in text
    assert (
        "The golden set has no wrong key values, so it cannot by itself show HIGH is more reliable than MEDIUM."
    ) in text
    assert "vendor or date" in text and "second read" in text  # what the test does not cover


def test_golden_set_with_a_wrong_key_value_is_said_so(mini):
    (config.GOLDEN_DIR / "a.json").write_text(
        golden_for("clean_exclusive", "a.png", total="99.00"), encoding="utf-8"
    )
    text = section(report(mini), 6)
    assert "The golden set has 1 receipt with a wrong key value." in text
    assert "no wrong key values" not in text


def test_report_goes_to_docs_eval_by_default(mini, monkeypatch, capsys):
    """Rev-68: out/ stays ignored; the report is kept with the docs."""
    assert config.PROJECT_ROOT / "docs" / "eval" == config.EVAL_REPORT_DIR
    monkeypatch.setattr(config, "EVAL_REPORT_DIR", mini / "docs-eval")
    assert main(["eval"]) == 0
    assert (mini / "docs-eval" / "report.md").is_file()


def test_ignore_rules_keep_the_cache_in_the_repository():
    text = (config.PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    rules = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    assert "/out/" in rules
    assert not {"cache", "cache/", "/cache", "/cache/", "docs/", "/docs/eval/"} & set(rules)


def test_live_runs_are_kept_out_of_the_repository():
    """Rev-70."""
    assert config.EVAL_LIVE_DIR == config.PROJECT_ROOT / "out" / "eval-live"


def test_published_csvs_are_committed_byte_for_byte():
    """Rev-71: results/ is not ignored and git does not rewrite its line endings."""
    ignored = (config.PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "results" not in ignored
    attributes = (config.PROJECT_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "results/*.csv -text" in attributes.splitlines()
    readme = (config.PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "results/receipts.csv" in readme and "results/line_items.csv" in readme


def test_live_takes_no_output_folder(mini, capsys):
    """Rev-74: a live report cannot be aimed at the committed one."""
    with pytest.raises(SystemExit) as exit_info:
        main(["eval", "--live", "--out", str(mini / "out")])
    assert exit_info.value.code == 2
    assert not (mini / "eval-live").exists()
