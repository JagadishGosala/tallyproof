"""The `claude-code` backend with a fake process runner (REQ-09, REQ-11, REQ-13). Gate: AC-10, AC-12 (backend part)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from builders import CLAUDE_USAGE, FakeRunner, case, claude_envelope, extraction_request, primary_json
from tallyproof import config, prompts
from tallyproof.extractors.base import ExtractionError, render_ocr_lines
from tallyproof.extractors.cached import CachedExtractor
from tallyproof.extractors.claude_code import ClaudeCodeExtractor
from tallyproof.parsing import parse_primary

STRUCTURED = json.loads(primary_json(case("clean_exclusive")))


def run(tmp_path, runner=None, environ=None, **request):
    runner = runner or FakeRunner(claude_envelope(STRUCTURED))
    extractor = ClaudeCodeExtractor(runner=runner, environ={} if environ is None else environ)
    response = extractor.extract(extraction_request(tmp_path, **request))
    return response, runner.calls[0]


def test_argv_cwd_and_timeout(tmp_path):
    """AC-10: flags, working directory = --add-dir holding the image, timeout."""
    _, call = run(tmp_path)
    argv = call["argv"]
    assert "-p" in argv
    for flag, value in [
        ("--model", "sonnet"), ("--tools", "Read"), ("--allowedTools", "Read"), ("--output-format", "json"),
    ]:
        assert argv[argv.index(flag) + 1] == value, flag
    assert json.loads(argv[argv.index("--json-schema") + 1]) == extraction_request(tmp_path).output_schema
    for flag in ("--safe-mode", "--no-session-persistence", "--strict-mcp-config"):
        assert flag in argv
    add_dir = argv[argv.index("--add-dir") + 1]
    assert Path(add_dir) == Path(call["cwd"]) != tmp_path
    assert call["files"] == {"receipt.png": (tmp_path / "prepared.png").read_bytes()}
    assert not Path(add_dir).exists()  # temporary
    assert call["timeout"] == config.CLAUDE_TIMEOUT_S == 180
    assert call["encoding"] == "utf-8" and call["capture_output"] is True
    assert call.get("shell", False) is False


def test_prompt_goes_to_stdin_with_numbered_lines(tmp_path):
    """AC-10 / REQ-09: the filled prompt template goes on stdin, not in argv."""
    _, call = run(tmp_path)
    prompt = call["input"]
    assert prompt.startswith("You are transcribing one receipt")
    assert str(Path(call["cwd"]) / "receipt.png") in prompt
    assert "OCR lines:\nL01: SANYU STATIONERY SHOP\nL02: DATE: 05/03/2018 14:22\n" in prompt
    assert "No OCR lines are available." not in prompt
    for marker in ("{image_path}", "{ocr_lines}", "[[IF_OCR]]", "[[ELSE]]", "[[END]]"):
        assert marker not in prompt
    assert not any("transcribing" in part or "SANYU" in part for part in call["argv"])


def test_prompt_without_ocr(tmp_path):
    """REQ-08: the request says no OCR lines are available."""
    _, call = run(tmp_path, layout=None)
    assert "No OCR lines are available." in call["input"]
    assert "L01:" not in call["input"] and "OCR lines:" not in call["input"]


def test_second_role_is_rejected(tmp_path):
    """Rev-46: the template is the primary prompt, so this backend only does the primary read."""
    runner = FakeRunner(claude_envelope(STRUCTURED))
    with pytest.raises(ValueError):
        ClaudeCodeExtractor(runner=runner, environ={}).extract(extraction_request(tmp_path, role="second"))
    assert runner.calls == []


def test_wrapper_text_comes_from_the_prompt_file(tmp_path):
    """Rev-46: the backend adds no wording of its own; it only fills the template."""
    template = "A {image_path}\n[[IF_OCR]]\nB\n{ocr_lines}\n[[ELSE]]\nC\n[[END]]\n"
    _, call = run(tmp_path, prompt_text=template, layout="parking_ticket")
    image = Path(call["cwd"]) / "receipt.png"
    assert call["input"] == (
        f"A {image}\nB\nL01: CENTRAL PARKING\nL02: ENTRY 20/08/2018 09:15\nL03: PARKING FEE RM 3.00\n"
    )
    _, call = run(tmp_path, prompt_text=template, layout=None)
    assert call["input"] == f"A {Path(call['cwd']) / 'receipt.png'}\nC\n"


def test_ocr_text_is_not_treated_as_a_placeholder(tmp_path):
    """Text printed on a document cannot change the prompt."""
    line = case("parking_ticket").ocr_lines[0].model_copy(update={"text": "{image_path} [[ELSE]]"})
    _, call = run(tmp_path, ocr_lines=[line])
    assert "L01: {image_path} [[ELSE]]" in call["input"]


@pytest.mark.parametrize("template", ["no placeholders", "{image_path} only"])
def test_incomplete_template_is_an_error(tmp_path, template):
    runner = FakeRunner(claude_envelope(STRUCTURED))
    with pytest.raises(ValueError, match="template"):
        ClaudeCodeExtractor(runner=runner, environ={}).extract(
            extraction_request(tmp_path, prompt_text=template)
        )
    assert runner.calls == []


def test_primary_template_holds_the_framing():
    """Rev-46: image path and OCR framing are part of the versioned prompt."""
    text = prompts.text("primary")
    for part in ("{image_path}", "{ocr_lines}", "OCR lines:", "No OCR lines are available.", "Read tool"):
        assert part in text
    assert "{image_path}" not in prompts.text("second")


def test_render_ocr_lines():
    assert render_ocr_lines(case("parking_ticket").ocr_lines).splitlines()[2] == "L03: PARKING FEE RM 3.00"


def test_environment(tmp_path):
    """AC-10 / Rev-40, Rev-45: three CLAUDE* variables survive; the others and both API keys are removed."""
    parent = {
        "PATH": "x",
        "CLAUDECODE": "1",
        "CLAUDE_CODE_ENTRYPOINT": "cli",
        "CLAUDE_PROJECT_DIR": "p",
        "claude_code_session_id": "s",
        "CLAUDE_CODE_OAUTH_TOKEN": "token",
        "CLAUDE_CONFIG_DIR": "dir",
        "CLAUDE_CODE_GIT_BASH_PATH": "bash",
        "ANTHROPIC_API_KEY": "a-key",
        "GEMINI_API_KEY": "g-key",
        "gemini_api_key": "g-key-lower",
    }
    _, call = run(tmp_path, environ=parent)
    assert call["env"] == {
        "PATH": "x",
        "CLAUDE_CODE_OAUTH_TOKEN": "token",
        "CLAUDE_CONFIG_DIR": "dir",
        "CLAUDE_CODE_GIT_BASH_PATH": "bash",
        "TALLYPROOF_EXTRACTION_SUBPROCESS": "1",
    }


def test_result_comes_from_structured_output(tmp_path):
    """AC-10: raw_text is the structured output; `result` is not used."""
    runner = FakeRunner(claude_envelope(STRUCTURED, result="something else"))
    response, _ = run(tmp_path, runner)
    assert parse_primary(response.raw_text) == case("clean_exclusive").primary
    assert (response.backend, response.model, response.prompt_version) == ("claude-code", "sonnet", "primary-v1")


@pytest.mark.parametrize(
    ("usage", "served"),
    [
        (CLAUDE_USAGE, "claude-sonnet-5"),
        ({"a": {"outputTokens": 900}, "claude-sonnet-5": {"outputTokens": 5}}, "a"),  # most output tokens
        ({}, "sonnet"),  # nothing reported: the requested id
        (None, "sonnet"),
        ({"x": {}}, "sonnet"),
    ],
)
def test_served_model(tmp_path, usage, served):
    """Rev-42."""
    response, _ = run(tmp_path, FakeRunner(claude_envelope(STRUCTURED, modelUsage=usage)))
    assert response.request_meta["served_model"] == served


def failure(tmp_path, runner):
    cache_dir = tmp_path / "c"
    extractor = CachedExtractor(ClaudeCodeExtractor(runner=runner, environ={}), cache_dir)
    with pytest.raises(ExtractionError) as caught:
        extractor.extract(extraction_request(tmp_path))
    assert not list(cache_dir.glob("*"))  # never cached
    return caught.value


@pytest.mark.parametrize(
    ("runner", "kind", "message"),
    [
        (FakeRunner("", returncode=1), "error", "exited with code 1"),
        (FakeRunner(error=subprocess.TimeoutExpired("claude", 180)), "timeout", "timed out after 180 s"),
        (FakeRunner("not json at all"), "error", "invalid output"),
        (FakeRunner("[1, 2]"), "error", "invalid output"),
        (FakeRunner(error=FileNotFoundError("claude")), "unavailable", "could not be started"),
    ],
)
def test_process_failures(tmp_path, runner, kind, message):
    """AC-12 (backend part): the message names the cause."""
    error = failure(tmp_path, runner)
    assert error.kind == kind and message in str(error)


@pytest.mark.parametrize(
    ("stdout", "message"),
    [
        (claude_envelope(STRUCTURED, is_error=True, subtype="error_max_turns"), "error_max_turns"),
        (claude_envelope(None, result="I could not read it"), "no structured_output"),
    ],
)
def test_error_replies_are_failures_and_not_cached(tmp_path, stdout, message):
    """AC-10 / Rev-41."""
    error = failure(tmp_path, FakeRunner(stdout))
    assert error.kind == "error" and message in str(error)


def _both_reasons() -> dict:
    """Breaks the text-or-reason rule, which the JSON schema alone does not express."""
    broken = json.loads(json.dumps(STRUCTURED))
    broken["total"]["null_reason"] = "illegible"
    return broken


@pytest.mark.parametrize(
    "structured",
    [{"vendor": 1}, {}, [], "text", _both_reasons()],
    ids=["wrong-type", "missing-keys", "array", "string", "text-and-reason"],
)
def test_schema_invalid_output_is_not_cached(tmp_path, structured):
    """AC-10 / Rev-49: a primary failure, nothing written."""
    runner = FakeRunner(claude_envelope(structured))
    error = failure(tmp_path, runner)
    assert error.kind == "error" and "invalid output" in str(error)
    assert len(runner.calls) == 1  # no automatic retry


def test_real_runner_is_guarded_in_tests(tmp_path):
    """REQ-52: without a fake runner, the test guard stops `claude` from starting."""
    with pytest.raises(RuntimeError, match="blocked in tests"):
        ClaudeCodeExtractor().extract(extraction_request(tmp_path))


def _cleanup_fails(monkeypatch):
    """Make removing the image in the temporary directory fail."""
    real_unlink = os.unlink

    def unlink(path, *args, **kwargs):
        if str(path).endswith("receipt.png"):
            raise OSError("file is locked")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", unlink)


def test_cleanup_error_does_not_replace_the_result(tmp_path, monkeypatch):
    runner = FakeRunner(claude_envelope(STRUCTURED))
    extractor = ClaudeCodeExtractor(runner=runner, environ={})
    request = extraction_request(tmp_path)
    with monkeypatch.context() as patch:
        _cleanup_fails(patch)
        response = extractor.extract(request)
    left_behind = Path(runner.calls[0]["cwd"])
    assert left_behind.exists()  # the cleanup really did fail
    shutil.rmtree(left_behind)
    assert parse_primary(response.raw_text) == case("clean_exclusive").primary


def test_cleanup_error_does_not_replace_the_real_error(tmp_path, monkeypatch):
    runner = FakeRunner(error=subprocess.TimeoutExpired("claude", 180))
    extractor = ClaudeCodeExtractor(runner=runner, environ={})
    request = extraction_request(tmp_path)
    with monkeypatch.context() as patch:
        _cleanup_fails(patch)
        with pytest.raises(ExtractionError) as caught:
            extractor.extract(request)
    shutil.rmtree(runner.calls[0]["cwd"])
    assert caught.value.kind == "timeout"
