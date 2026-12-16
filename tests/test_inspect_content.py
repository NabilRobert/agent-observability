"""The Inspect replay records no content by default, even where Inspect
mixes content into fields that are usually labels: a model error whose
text isn't an exception's class, and a score whose value is free text.
Built from a minimal sample, without an .eval file."""

from typing import Any

from opentelemetry.sdk.trace import ReadableSpan

from replay.inspect.mapping import Sample, resource_for, spans_for

MARKER = "zzcontent7f1"
RESOURCE = resource_for("runs/synthetic")
T = "2026-10-24T07:42:"


def _sample(events: list[dict[str, Any]], scores: dict[str, Any] | None = None) -> Sample:
    data: dict[str, Any] = {
        "id": "e01",
        "epoch": 1,
        "uuid": "sample-uuid-content",
        "started_at": T + "00.000100+00:00",
        "completed_at": T + "09.000000+00:00",
        "scores": scores or {},
        "events": events,
    }
    return Sample("synthetic", "eval-1", "task", "openai-api/provider/gpt-5-mini", data)


def _failed_model_call(error: str) -> dict[str, Any]:
    return {
        "event": "model",
        "uuid": "m1",
        "model": "openai-api/provider/gpt-5-mini",
        "timestamp": T + "00.100000+00:00",
        "error": error,
    }


def _attribute_text(spans: list[ReadableSpan]) -> str:
    return "\n".join(f"{k}={v}" for s in spans for k, v in (s.attributes or {}).items())


def test_a_model_error_that_isnt_an_exception_class_records_no_text() -> None:
    sample = _sample([_failed_model_call(f"upstream refused the prompt {MARKER}")])
    spans = spans_for(sample, resource=RESOURCE)
    assert MARKER not in _attribute_text(spans)
    (call,) = [s for s in spans if s.name.startswith("chat")]
    assert (call.attributes or {})["error.type"] == "inspect.model_error"


def test_a_model_error_keeps_its_exception_class() -> None:
    sample = _sample([_failed_model_call(f"openai.RateLimitError('{MARKER}')")])
    (call,) = [s for s in spans_for(sample, resource=RESOURCE) if s.name.startswith("chat")]
    assert (call.attributes or {})["error.type"] == "openai.RateLimitError"


def test_a_free_text_score_is_recorded_only_with_content_capture() -> None:
    sample = _sample([], scores={"judge": {"value": {"verdict": f"looks right {MARKER}"}}})
    assert MARKER not in _attribute_text(spans_for(sample, resource=RESOURCE))
    captured = spans_for(sample, resource=RESOURCE, include_content=True)
    assert (captured[0].attributes or {})["inspect.score.judge.verdict"] == f"looks right {MARKER}"


def test_inspects_score_labels_and_numbers_are_always_recorded() -> None:
    sample = _sample([], scores={"match": {"value": "C"}, "suite": {"value": {"strict": 0.5}}})
    (root,) = [s for s in spans_for(sample, resource=RESOURCE) if s.parent is None]
    attributes = root.attributes or {}
    assert attributes["inspect.score.match.value"] == "C"
    assert attributes["inspect.score.suite.strict"] == 0.5
