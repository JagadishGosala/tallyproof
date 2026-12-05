"""Raw model response text → PrimaryExtraction / SecondRead, or ParseError (REQ-10).

A response is valid only if it is JSON that validates against the schema (SPEC §5), including
"exactly one of text and null_reason" per field. No repair: anything else is invalid output.
"""

from pydantic import BaseModel, ValidationError

from tallyproof.models import PrimaryExtraction, SecondRead


class ParseError(ValueError):
    """The model response is invalid output."""


def _parse(model: type[BaseModel], raw_text: str):
    if not isinstance(raw_text, str):
        raise TypeError(f"expected response text (str), got {type(raw_text).__name__}")
    try:
        return model.model_validate_json(raw_text)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "response"
        raise ParseError(f"invalid output: {where}: {first['msg']} ({exc.error_count()} error(s))") from exc


def parse_primary(raw_text: str) -> PrimaryExtraction:
    return _parse(PrimaryExtraction, raw_text)


def parse_second(raw_text: str) -> SecondRead:
    return _parse(SecondRead, raw_text)
