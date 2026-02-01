from astraforge.devfactory.relaunch import build_relaunch_request
from astraforge.domain.models.request import Request, RequestPayload


def test_build_relaunch_request_copies_pipeline_settings() -> None:
    source = Request(
        id="req-1",
        user_id="user-1",
        tenant_id="tenant-1",
        source="devfactory",
        sender="source@example.com",
        payload=RequestPayload(
            title="Original title",
            description="Original prompt",
            context={},
            attachments=[],
        ),
        metadata={
            "project": {"repository": "org/repo", "branch": "main"},
            "pipeline": {
                "workflow_template": "feature-simple",
                "workflow_version": "0.1",
                "validation_mode": "yolo_light",
                "current_phase_id": "intake",
                "phases": [{"id": "intake"}],
                "visited_phases": ["intake"],
                "validation_gates": {"intake": {"status": "pending"}},
                "status": "running",
            },
            "llm": {"provider": "openai", "model": "gpt-4o"},
        },
    )

    relaunch = build_relaunch_request(
        source,
        new_id="req-2",
        user_id="user-2",
        sender="new@example.com",
    )

    assert relaunch.id == "req-2"
    assert relaunch.user_id == "user-2"
    assert relaunch.tenant_id == "tenant-1"
    assert relaunch.payload.description == "Original prompt"
    assert relaunch.metadata["project"] == {"repository": "org/repo", "branch": "main"}
    assert relaunch.metadata["pipeline"]["workflow_template"] == "feature-simple"
    assert relaunch.metadata["pipeline"]["validation_mode"] == "yolo_light"
    assert relaunch.metadata["pipeline"]["phases"] == []
    assert relaunch.metadata["pipeline"]["visited_phases"] == []
    assert relaunch.metadata["pipeline"]["validation_gates"] == {}
    assert relaunch.metadata["pipeline"]["status"] == "pending"
    assert relaunch.metadata["llm"] == {"provider": "openai", "model": "gpt-4o"}


def test_build_relaunch_request_requires_workflow_template() -> None:
    source = Request(
        id="req-1",
        user_id="user-1",
        tenant_id="tenant-1",
        source="devfactory",
        sender="source@example.com",
        payload=RequestPayload(
            title="Original title",
            description="Original prompt",
            context={},
            attachments=[],
        ),
        metadata={"pipeline": {}},
    )

    try:
        build_relaunch_request(
            source,
            new_id="req-2",
            user_id="user-2",
            sender="new@example.com",
        )
    except ValueError as exc:
        assert "workflow_template" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing workflow_template")
