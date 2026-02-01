from astraforge.devfactory.tasks import _normalize_run_log_event


def test_normalize_run_log_event_adds_type_and_ids() -> None:
    event = {"event": "status", "message": "Ready"}

    payload = _normalize_run_log_event(event, request_id="req-1", run_id="run-1")

    assert payload["type"] == "status"
    assert payload["request_id"] == "req-1"
    assert payload["run_id"] == "run-1"
    assert "request_id" not in event
    assert "run_id" not in event


def test_normalize_run_log_event_preserves_type() -> None:
    event = {"type": "log", "event": "status"}

    payload = _normalize_run_log_event(event, request_id="req-1")

    assert payload["type"] == "log"
