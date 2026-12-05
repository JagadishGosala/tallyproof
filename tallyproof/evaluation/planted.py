"""Planted errors: change an extraction and see whether the band notices (REQ-47; §9.3). Pure.

P1–P5 change the primary only, which imitates a primary misread. P6 (Rev-69) makes the second read
misread the total in the same way, so only grounding and arithmetic can notice. The OCR lines are
never changed.
"""

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from tallyproof.confidence import assign_band
from tallyproof.models import Band, Evidence, Field, PrimaryExtraction
from tallyproof.money import format_amount
from tallyproof.validate import validate
from tallyproof.validate.findings import amount, same_amount

_TAX_STEP = Decimal("0.10")  # P5, fixed by §9.3


def _with_text(field: Field, text: str) -> Field:
    return field.model_copy(update={"text": text})  # the citation is kept


def _next_digit(text: str) -> str:
    """The first digit after the decimal point (else the units digit) raised by one, 9 becoming 0."""
    found = re.search(r"(?<=\.)\d", text) or re.search(r"\d(?=\D*$)", text)
    return text[: found.start()] + str((int(found.group()) + 1) % 10) + text[found.end() :]


def _digit_change(primary: PrimaryExtraction) -> PrimaryExtraction | None:
    if amount(primary.total) is None:
        return None
    return primary.model_copy(update={"total": _with_text(primary.total, _next_digit(primary.total.text))})


def _swap(primary: PrimaryExtraction) -> PrimaryExtraction | None:
    subtotal, total = amount(primary.subtotal), amount(primary.total)
    if subtotal is None or total is None or subtotal == total:
        return None
    return primary.model_copy(update={"subtotal": primary.total, "total": primary.subtotal})


def _drop_line(primary: PrimaryExtraction) -> PrimaryExtraction | None:
    rows = primary.line_items
    if len(rows) < 2:
        return None
    for index, row in enumerate(rows):
        value = amount(row.amount)
        if value is not None and value != 0:
            return primary.model_copy(update={"line_items": [*rows[:index], *rows[index + 1 :]]})
    return None


def _decimal_shift(primary: PrimaryExtraction) -> PrimaryExtraction | None:
    value = amount(primary.total)
    if value is None:
        return None
    shifted = (value * 10).quantize(Decimal(1).scaleb(value.as_tuple().exponent))
    return primary.model_copy(update={"total": _with_text(primary.total, format_amount(shifted))})


def _tax_change(primary: PrimaryExtraction) -> PrimaryExtraction | None:
    value = amount(primary.tax)
    if value is None:
        return None
    return primary.model_copy(update={"tax": _with_text(primary.tax, format_amount(value + _TAX_STEP))})


MUTATIONS = {
    "P1": ("one digit of the total changed", _digit_change),
    "P2": ("subtotal and total swapped", _swap),
    "P3": ("a line item removed", _drop_line),
    "P4": ("total multiplied by 10", _decimal_shift),
    "P5": ("tax raised by 0.10", _tax_change),
    "P6": ("same digit of the total changed in both reads", _digit_change),
}
SHARED_MISREAD = "P6"


# The mutations that change a key value (the total); P3 and P5 change lines and tax only.
CHANGES_TOTAL = ("P1", "P2", "P4")


@dataclass(frozen=True)
class Outcome:
    evidence: Evidence  # the mutated evidence
    band: Band  # of the mutated evidence
    detected: bool  # mutated band is LOW or FAILED
    flagged: bool  # a finding code that the unmutated document did not have


@dataclass
class Count:
    applicable: int = 0
    detected: int = 0
    flagged: int = 0
    not_applicable: int = 0


def mutate(name: str, primary: PrimaryExtraction) -> PrimaryExtraction | None:
    """The mutated primary extraction, or None if the values the mutation needs are not there."""
    return MUTATIONS[name][1](primary)


def apply(name: str, evidence: Evidence) -> Evidence | None:
    """The mutated evidence, or None if not applicable. P6 also needs a second total equal to the primary's."""
    changed = mutate(name, evidence.primary)
    if changed is None:
        return None
    update = {"primary": changed}
    if name == SHARED_MISREAD:
        second = evidence.second
        other = None if second is None else amount(second.total)
        if other is None or not same_amount(amount(evidence.primary.total), other):
            return None
        total = second.total.model_copy(update={"text": _next_digit(second.total.text)})
        update["second"] = second.model_copy(update={"total": total})
    return evidence.model_copy(update=update)


def plant(name: str, evidence: Evidence) -> Outcome | None:
    """None if not applicable: the document must be MEDIUM or HIGH and have the values (§9.3)."""
    before = validate(evidence)
    if evidence.primary is None or assign_band(before, evidence) not in (Band.MEDIUM, Band.HIGH):
        return None
    mutated = apply(name, evidence)
    if mutated is None:
        return None
    after = validate(mutated)
    band = assign_band(after, mutated)
    return Outcome(
        evidence=mutated,
        band=band,
        detected=band in (Band.LOW, Band.FAILED),
        flagged=bool({f.code for f in after} - {f.code for f in before}),
    )


def spread(documents: list[Evidence]) -> dict[str, Counter]:
    """Mutation → how many mutated copies end in each band."""
    return {
        name: Counter(outcome.band for e in documents if (outcome := plant(name, e)) is not None)
        for name in MUTATIONS
    }


def tally(documents: list[Evidence]) -> dict[str, Count]:
    counts = {name: Count() for name in MUTATIONS}
    for name, count in counts.items():
        for evidence in documents:
            outcome = plant(name, evidence)
            if outcome is None:
                count.not_applicable += 1
                continue
            count.applicable += 1
            count.detected += outcome.detected
            count.flagged += outcome.flagged
    return counts
