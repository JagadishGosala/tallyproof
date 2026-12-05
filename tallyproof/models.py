"""Pydantic v2 types (SPEC §5; DESIGN §4).

Model responses carry printed text only; parsing to Decimal / dates happens in money.py
and dates.py. No type here has a confidence or certainty field (REQ-33).
"""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

NullReason = Literal["not_printed", "illegible", "partly_legible"]


class _Model(BaseModel):
    # Unknown keys in a response are ignored (SPEC §5.2), e.g. a self-reported "confidence".
    model_config = ConfigDict(extra="ignore", frozen=True)


def _collapse(text: str | None) -> str | None:
    if text is None:
        return None
    collapsed = " ".join(text.split())
    if not collapsed:
        raise ValueError("text must be the printed value or null; empty text is not a value")
    return collapsed


def _check_text_xor_reason(text: str | None, null_reason: str | None) -> None:
    if (text is None) == (null_reason is None):
        raise ValueError("exactly one of `text` and `null_reason` must be set")


class Field(_Model):
    """One primary-extraction value: printed text with cited OCR line ids, or null with a reason (SPEC §5.1)."""

    text: str | None
    lines: list[str]
    null_reason: NullReason | None

    @field_validator("text")
    @classmethod
    def _collapse_text(cls, value: str | None) -> str | None:
        return _collapse(value)

    @model_validator(mode="after")
    def _text_xor_reason(self):
        _check_text_xor_reason(self.text, self.null_reason)
        return self


class LineItem(_Model):
    description: Field
    quantity: Field
    unit_price: Field
    amount: Field


class TaxSummaryRow(_Model):
    rate: Field
    base: Field
    tax: Field


class PrimaryExtraction(_Model):
    """Primary response (SPEC §5.2). Key fields: vendor, date, total."""

    vendor: Field
    date: Field
    currency: Field
    line_items: list[LineItem]
    subtotal: Field
    discount: Field
    service_charge: Field
    tax: Field
    rounding: Field
    total: Field
    paid: Field
    change: Field
    tax_rate: Field
    tax_summary: list[TaxSummaryRow]


class SecondField(_Model):
    """One second-read value: printed text or null with a reason; no citations (SPEC §5.3)."""

    text: str | None
    null_reason: NullReason | None

    @field_validator("text")
    @classmethod
    def _collapse_text(cls, value: str | None) -> str | None:
        return _collapse(value)

    @model_validator(mode="after")
    def _text_xor_reason(self):
        _check_text_xor_reason(self.text, self.null_reason)
        return self


class SecondRead(_Model):
    """Independent image-only second read (SPEC §5.3)."""

    vendor: SecondField
    date: SecondField
    subtotal: SecondField
    tax: SecondField
    total: SecondField
    currency: SecondField


def primary_schema() -> dict:
    """JSON schema sent with the primary request (REQ-09)."""
    return PrimaryExtraction.model_json_schema()


def second_schema() -> dict:
    """JSON schema sent with the second-read request (REQ-14)."""
    return SecondRead.model_json_schema()


class OcrLine(_Model):
    """A numbered OCR line (REQ-07). `box` is four (x, y) corner points."""

    id: str
    text: str
    score: float
    box: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]


class Quality(_Model):
    """Image quality metrics (REQ-05)."""

    content_width: int
    content_height: int
    sharpness: float
    contrast: float


class Severity(StrEnum):
    FAIL = "fail"
    HARD = "hard"
    SOFT = "soft"
    INFO = "info"


class Band(StrEnum):
    FAILED = "FAILED"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Finding(_Model):
    """A validation result (REQ-23): code, severity, optional field, plain-English message."""

    code: str
    severity: Severity
    field: str | None = None
    message: str


class Evidence(_Model):
    """Everything validate() and assign_band() see for one document (DESIGN §4).

    `ocr_lines` None or empty means OCR unavailable; `second` None means the second read is
    unavailable. Nothing here is a model-reported score.
    """

    ocr_lines: list[OcrLine] | None
    primary: PrimaryExtraction | None
    primary_error: str | None = None
    second: SecondRead | None
    second_unavailable_reason: str | None = None
    reference_date: date
    duplicate_of: str | None = None

    @model_validator(mode="after")
    def _primary_or_error(self):
        if (self.primary is None) == (self.primary_error is None):
            raise ValueError("exactly one of `primary` and `primary_error` must be set")
        return self

    @property
    def ocr_available(self) -> bool:
        return bool(self.ocr_lines)
