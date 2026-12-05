"""Second-read backend: Gemini, image and prompt only (REQ-14, REQ-15, REQ-22; SPEC Rev-35, Rev-37, Rev-42, Rev-44).

Error messages carry the status code or exception type only, never the service's text or the key.
"""

import os
import time
from collections.abc import Callable, Mapping

from google import genai
from google.genai import errors, types

from tallyproof import config
from tallyproof.extractors.base import ExtractionError, ExtractionRequest, ExtractionResponse, utc_now
from tallyproof.parsing import ParseError, parse_second

_RETRIED = (429, 503)


def make_client(api_key: str, timeout_ms: int) -> genai.Client:
    """The SDK makes a single attempt by default, so the one retry is ours."""
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms))


def _retry_wait(error: errors.APIError) -> float:
    """min(server retry delay, GEMINI_RETRY_MAX_WAIT_S); the maximum when none is given (Rev-37)."""
    maximum = float(config.GEMINI_RETRY_MAX_WAIT_S)
    try:
        for detail in error.details["error"]["details"]:
            if str(detail.get("@type", "")).endswith("RetryInfo"):
                return min(float(detail["retryDelay"].removesuffix("s")), maximum)
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return maximum


def _valid_reply(text: str | None) -> str:
    """An empty or invalid reply is a failure, so it is never cached (Rev-44)."""
    if not text or not text.strip():
        raise ExtractionError("error", "invalid output: gemini returned no text")
    try:
        parse_second(text)
    except ParseError as exc:
        raise ExtractionError("error", "invalid output: gemini reply does not match the schema") from exc
    return text


class GeminiExtractor:
    backend = "gemini"

    def __init__(
        self,
        model: str = config.GEMINI_MODEL,
        client_factory: Callable = make_client,
        environ: Mapping[str, str] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.model = model
        self._client_factory = client_factory
        self._environ = environ
        self._sleep = sleep

    def extract(self, request: ExtractionRequest) -> ExtractionResponse:
        if request.role != "second":
            raise ValueError("the gemini backend only does the second read")
        environ = os.environ if self._environ is None else self._environ
        api_key = environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ExtractionError("unavailable", "no GEMINI_API_KEY")
        response = self._generate(self._client_factory(api_key, config.GEMINI_TIMEOUT_S * 1000), request)
        text = _valid_reply(response.text)
        return ExtractionResponse(
            raw_text=text,
            backend=self.backend,
            model=self.model,
            prompt_version=request.prompt_version,
            created_at=utc_now(),
            request_meta={"served_model": response.model_version or self.model},
        )

    def _generate(self, client, request: ExtractionRequest):
        contents = [
            types.Part.from_bytes(data=request.image_path.read_bytes(), mime_type="image/png"),
            request.prompt_text,
        ]
        options = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=request.output_schema,
        )
        retried = False
        while True:
            try:
                return client.models.generate_content(model=self.model, contents=contents, config=options)
            except errors.APIError as exc:
                if exc.code in _RETRIED and not retried:
                    retried = True
                    self._sleep(_retry_wait(exc))
                    continue
                kind = "rate_limited" if exc.code == 429 else "error"
                raise ExtractionError(kind, f"gemini returned HTTP {exc.code}") from exc
            except Exception as exc:  # transport failures from whichever HTTP library the SDK uses
                if "Timeout" in type(exc).__name__:
                    raise ExtractionError(
                        "timeout", f"gemini timed out after {config.GEMINI_TIMEOUT_S} s"
                    ) from exc
                raise ExtractionError("error", f"gemini request failed ({type(exc).__name__})") from exc
