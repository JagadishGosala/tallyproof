"""Extraction data model and response parsing (REQ-10, REQ-33; SPEC §5). Gate: AC-09, AC-32 (schema part)."""

import json

import pytest

from builders import CASES, LAYOUTS, case, primary_json, second_json
from tallyproof.models import Field, PrimaryExtraction, SecondRead, primary_schema, second_schema
from tallyproof.parsing import ParseError, parse_primary, parse_second


def _clean_primary() -> dict:
    return json.loads(primary_json(case("clean_exclusive")))


# --- AC-09 (REQ-10): valid responses parse; invalid output is rejected ---


@pytest.mark.parametrize("name", sorted(LAYOUTS))
def test_builder_responses_parse(name):
    """AC-09: primary_json(case(...)) parses back to the same PrimaryExtraction; same for the second read."""
    ev = case(name)
    assert parse_primary(primary_json(ev)) == ev.primary
    assert parse_second(second_json(ev)) == ev.second


def test_text_and_reason_both_set_is_invalid():
    """AC-09: a field with both `text` and `null_reason` is invalid output."""
    data = _clean_primary()
    data["total"] = {"text": "12.50", "lines": ["L07"], "null_reason": "illegible"}
    with pytest.raises(ParseError, match="invalid output"):
        parse_primary(json.dumps(data))


def test_text_and_reason_both_null_is_invalid():
    """AC-09 / SPEC §5.1: exactly one of `text` and `null_reason`."""
    data = _clean_primary()
    data["vendor"] = {"text": None, "lines": [], "null_reason": None}
    with pytest.raises(ParseError, match="invalid output"):
        parse_primary(json.dumps(data))


def test_not_json_is_invalid():
    """AC-09: text that is not JSON is invalid output."""
    with pytest.raises(ParseError, match="invalid output"):
        parse_primary("not json")
    with pytest.raises(ParseError, match="invalid output"):
        parse_second("not json")


@pytest.mark.parametrize("raw", ["[]", '"12.50"', "{}", "null"])
def test_wrong_shape_is_invalid(raw):
    """AC-09: JSON that does not match the schema (wrong type, missing keys) is invalid output."""
    with pytest.raises(ParseError, match="invalid output"):
        parse_primary(raw)


def test_missing_key_is_invalid():
    """AC-09: every key of PrimaryExtraction is required."""
    data = _clean_primary()
    del data["total"]
    with pytest.raises(ParseError, match="invalid output"):
        parse_primary(json.dumps(data))


def test_extra_confidence_key_is_dropped():
    """AC-09: an extra `confidence` key (document or field level) parses and is dropped."""
    data = _clean_primary()
    data["confidence"] = 0.97
    data["total"]["confidence"] = "high"
    parsed = parse_primary(json.dumps(data))
    dumped = parsed.model_dump()
    assert "confidence" not in dumped
    assert "confidence" not in dumped["total"]
    assert parsed == case("clean_exclusive").primary


def test_second_read_invariant_and_extra_keys():
    """AC-09: the second read follows the same text/null_reason rule and drops extra keys."""
    data = json.loads(second_json(case("clean_exclusive")))
    data["certainty"] = 1
    assert "certainty" not in parse_second(json.dumps(data)).model_dump()
    data["total"] = {"text": None, "null_reason": None}
    with pytest.raises(ParseError, match="invalid output"):
        parse_second(json.dumps(data))


def test_text_whitespace_collapsed_and_empty_text_rejected():
    """SPEC §5.1: `text` is the printed value with whitespace collapsed; empty text is not a value."""
    assert Field(text="  PEN   BLUE \n", lines=["L03"], null_reason=None).text == "PEN BLUE"
    with pytest.raises(ValueError):
        Field(text="   ", lines=[], null_reason=None)


def test_parse_rejects_non_str():
    """REQ-10: the parser takes the raw response text."""
    with pytest.raises(TypeError):
        parse_primary(b"{}")


# --- AC-32 (REQ-33), schema part: no confidence or certainty property anywhere ---


def _property_names(schema) -> set[str]:
    names = set()
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                names.update(value)
            names |= _property_names(value)
    elif isinstance(schema, list):
        for value in schema:
            names |= _property_names(value)
    return names


@pytest.mark.parametrize("schema_fn", [primary_schema, second_schema])
def test_schemas_have_no_confidence_property(schema_fn):
    """AC-32 (schema part): the response schemas never ask for a confidence or certainty score."""
    names = _property_names(schema_fn())
    assert names, "schema has no properties"
    assert not [n for n in names if "confiden" in n.lower() or "certain" in n.lower()]


def test_schemas_cover_spec_keys():
    """SPEC §5.2/§5.3: the exported schemas list the specified top-level keys."""
    assert set(primary_schema()["properties"]) == set(PrimaryExtraction.model_fields)
    assert set(PrimaryExtraction.model_fields) == {
        "vendor", "date", "currency", "line_items", "subtotal", "discount", "service_charge",
        "tax", "rounding", "total", "paid", "change", "tax_rate", "tax_summary",
    }
    assert set(second_schema()["properties"]) == set(SecondRead.model_fields) == {
        "vendor", "date", "subtotal", "tax", "total", "currency",
    }


# --- builder sanity (fixture source for AC-09 and batch B) ---


@pytest.mark.parametrize("name", sorted(LAYOUTS))
def test_builder_citations_exist(name):
    """SPEC §11: every value the builder cites points at an OCR line it created."""
    ev = case(name)
    ids = {line.id for line in ev.ocr_lines}
    fields = [getattr(ev.primary, k) for k in ("vendor", "date", "currency", "subtotal", "discount",
                                               "service_charge", "tax", "tax_rate", "rounding", "total",
                                               "paid", "change")]
    fields += [f for item in ev.primary.line_items for f in (item.description, item.quantity, item.unit_price, item.amount)]
    fields += [f for row in ev.primary.tax_summary for f in (row.rate, row.base, row.tax)]
    for f in fields:
        if f.text is not None:
            assert f.lines and set(f.lines) <= ids


def test_clean_layouts_expect_high_with_no_findings():
    """SPEC §11 / AC-23: every clean layout is listed in CASES as HIGH with no codes."""
    assert set(LAYOUTS) <= set(CASES)
    for name in LAYOUTS:
        assert CASES[name].band == "HIGH"
        assert CASES[name].codes == ()
