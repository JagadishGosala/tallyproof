"""The Gemini second-read backend with a fake client and sleeper (REQ-14, REQ-15). Gate: AC-13, AC-08 (request part)."""

import json

import httpx2  # the SDK's own HTTP library
import pytest
from google.genai import errors

from builders import FakeRunner, case, extraction_request, second_json
from tallyproof import config
from tallyproof.extractors import get_extractor
from tallyproof.extractors.base import ExtractionError
from tallyproof.extractors.cached import CachedExtractor
from tallyproof.extractors.gemini import GeminiExtractor
from tallyproof.parsing import parse_second
from tallyproof.validate import validate

ENV = {"GEMINI_API_KEY": "test-key-123"}
RAW = second_json(case("clean_exclusive"))


class Response:
    def __init__(self, text=RAW, model_version="gemini-served-001"):
        self.text, self.model_version = text, model_version


class FakeClient:
    """Plays back a list of responses / exceptions and records what it was asked."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes) or [Response()]
        self.calls, self.created = [], []
        self.models = self

    def factory(self, api_key, timeout_ms):
        self.created.append((api_key, timeout_ms))
        return self

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def api_error(code, retry_delay=None):
    details = []
    if retry_delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay})
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": {"code": code, "message": "m test-key-123", "status": "S", "details": details}})


def extractor(client, environ=ENV):
    waits = []
    return GeminiExtractor(client_factory=client.factory, environ=environ, sleep=waits.append), waits


def request(tmp_path, **updates):
    return extraction_request(tmp_path, role="second", **updates)


def test_model_is_configured():
    """Rev-35."""
    assert config.GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_call_shape(tmp_path):
    """AC-13 / AC-08: model, response_json_schema, temperature 0, timeout; image and prompt only."""
    client = FakeClient()
    backend, _ = extractor(client)
    # OCR lines on the request must still not be sent (REQ-14).
    sent = request(tmp_path, ocr_lines=case("clean_exclusive").ocr_lines)
    response = backend.extract(sent)

    assert client.created == [("test-key-123", config.GEMINI_TIMEOUT_S * 1000)]
    call = client.calls[0]
    assert call["model"] == config.GEMINI_MODEL
    options = call["config"]
    assert (options.temperature, options.response_mime_type) == (0, "application/json")
    assert options.response_json_schema == sent.output_schema and options.response_schema is None
    image, prompt = call["contents"]
    assert image.inline_data.mime_type == "image/png"
    assert image.inline_data.data == sent.image_path.read_bytes()
    assert prompt == sent.prompt_text
    assert parse_second(response.raw_text) == case("clean_exclusive").second
    assert (response.backend, response.model) == ("gemini", config.GEMINI_MODEL)
    assert response.request_meta == {"served_model": "gemini-served-001"}


def test_served_model_falls_back_to_the_requested_id(tmp_path):
    """Rev-42."""
    backend, _ = extractor(FakeClient(Response(model_version=None)))
    assert backend.extract(request(tmp_path)).request_meta["served_model"] == config.GEMINI_MODEL


def test_served_model_is_recorded_and_key_is_not(tmp_path):
    """AC-15 (Gemini): record keeps the requested id in its name and the served id inside."""
    backend, _ = extractor(FakeClient())
    CachedExtractor(backend, tmp_path / "c").extract(request(tmp_path))
    path = next((tmp_path / "c").iterdir())
    assert path.name.endswith(f"__second-v1__gemini-{config.GEMINI_MODEL}.json")
    content = path.read_text(encoding="utf-8")
    assert json.loads(content)["request_meta"]["served_model"] == "gemini-served-001"
    assert "test-key-123" not in content


@pytest.mark.parametrize("environ", [{}, {"GEMINI_API_KEY": ""}])
def test_no_key(tmp_path, environ):
    """AC-13: no key → unavailable, nothing is called, and the document gets SECOND_READ_UNAVAILABLE."""
    client = FakeClient()
    backend, _ = extractor(client, environ)
    with pytest.raises(ExtractionError) as caught:
        backend.extract(request(tmp_path))
    assert caught.value.kind == "unavailable" and "GEMINI_API_KEY" in str(caught.value)
    assert client.created == []
    evidence = case("clean_exclusive").model_copy(
        update={"second": None, "second_unavailable_reason": str(caught.value)}
    )
    assert [f.code for f in validate(evidence)] == ["SECOND_READ_UNAVAILABLE"]


@pytest.mark.parametrize("code", [429, 503])
def test_one_retry_then_success(tmp_path, code):
    """AC-13."""
    client = FakeClient(api_error(code, "7s"), Response())
    backend, waits = extractor(client)
    assert backend.extract(request(tmp_path)).raw_text == RAW
    assert len(client.calls) == 2 and waits == [7.0]


@pytest.mark.parametrize(("code", "kind"), [(429, "rate_limited"), (503, "error")])
def test_twice_is_unavailable(tmp_path, code, kind):
    """AC-13: exactly one retry; nothing is cached."""
    client = FakeClient(api_error(code), api_error(code), Response())
    backend, waits = extractor(client)
    cached = CachedExtractor(backend, tmp_path / "c")
    with pytest.raises(ExtractionError) as caught:
        cached.extract(request(tmp_path))
    assert caught.value.kind == kind and str(code) in str(caught.value)
    assert "test-key-123" not in str(caught.value)
    assert len(client.calls) == 2 and len(waits) == 1
    assert not list((tmp_path / "c").glob("*"))


@pytest.mark.parametrize(
    ("delay", "waited"),
    [("7s", 7.0), ("0.5s", 0.5), ("120s", 30.0), (None, 30.0), ("soon", 30.0)],
)
def test_wait_is_the_server_delay_capped(tmp_path, delay, waited):
    """AC-13 / Rev-37: min(server delay, GEMINI_RETRY_MAX_WAIT_S); the maximum when none is given."""
    backend, waits = extractor(FakeClient(api_error(429, delay), Response()))
    backend.extract(request(tmp_path))
    assert waits == [waited]
    assert config.GEMINI_RETRY_MAX_WAIT_S == 30


@pytest.mark.parametrize(
    ("failure", "kind"),
    [
        (api_error(400), "error"),
        (api_error(500), "error"),
        (httpx2.ReadTimeout("slow"), "timeout"),
        (httpx2.ConnectError("no route test-key-123"), "error"),
    ],
)
def test_other_failures_are_not_retried(tmp_path, failure, kind):
    """REQ-15."""
    client = FakeClient(failure, Response())
    backend, waits = extractor(client)
    with pytest.raises(ExtractionError) as caught:
        backend.extract(request(tmp_path))
    assert caught.value.kind == kind and "test-key-123" not in str(caught.value)
    assert len(client.calls) == 1 and waits == []


@pytest.mark.parametrize(
    "text",
    [None, "", "   ", "not json", "{}", '{"vendor": 1}', "[]"],
    ids=["none", "empty", "blank", "not-json", "missing-keys", "wrong-type", "array"],
)
def test_empty_or_invalid_reply_is_not_cached(tmp_path, text):
    """AC-13 / Rev-44: a failure, not retried, nothing written."""
    client = FakeClient(Response(text=text), Response())
    backend, waits = extractor(client)
    with pytest.raises(ExtractionError) as caught:
        CachedExtractor(backend, tmp_path / "c").extract(request(tmp_path))
    assert caught.value.kind == "error" and "invalid output" in str(caught.value)
    assert len(client.calls) == 1 and waits == []
    assert not list((tmp_path / "c").glob("*"))


def test_primary_role_is_rejected(tmp_path):
    """REQ-14: this backend only does the image-only second read."""
    client = FakeClient()
    backend, _ = extractor(client)
    with pytest.raises(ValueError):
        backend.extract(extraction_request(tmp_path))
    assert client.calls == []


def test_real_client_gets_the_timeout():
    """Rev-35: the SDK client is built with the timeout in milliseconds (no network at construction)."""
    from tallyproof.extractors.gemini import make_client

    client = make_client("dummy-not-a-key", 60_000)
    assert client._api_client._http_options.timeout == 60_000


def test_factory_live_second_is_cache_first_gemini(tmp_path):
    live = get_extractor("second", offline=False, cache_dir=tmp_path)
    assert isinstance(live, CachedExtractor) and isinstance(live.inner, GeminiExtractor)
    assert (live.backend, live.model) == ("gemini", config.GEMINI_MODEL)
