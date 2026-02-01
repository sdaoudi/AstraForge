"""Helpers for relaunching DevFactory pipelines."""

from __future__ import annotations

from astraforge.domain.models.request import Request, RequestPayload, RequestState


def build_relaunch_request(
    source: Request,
    *,
    new_id: str,
    user_id: str,
    sender: str,
) -> Request:
    prompt = (source.payload.description or source.payload.title or "").strip()
    if not prompt:
        raise ValueError("Source request is missing a prompt.")

    pipeline = source.metadata.get("pipeline", {})
    workflow_template = pipeline.get("workflow_template")
    if not workflow_template:
        raise ValueError("Source pipeline is missing workflow_template.")

    pipeline_metadata = {
        "workflow_template": workflow_template,
        "workflow_version": pipeline.get("workflow_version", "0.1"),
        "validation_mode": pipeline.get("validation_mode", "yolo_light"),
        "current_phase_id": None,
        "phases": [],
        "visited_phases": [],
        "validation_gates": {},
        "status": "pending",
    }

    metadata = {
        "project": dict(source.metadata.get("project", {})),
        "pipeline": pipeline_metadata,
    }

    llm_config = source.metadata.get("llm")
    if isinstance(llm_config, dict) and llm_config:
        metadata["llm"] = dict(llm_config)

    relaunch = Request(
        id=new_id,
        user_id=user_id,
        tenant_id=source.tenant_id,
        source="devfactory",
        sender=sender or source.sender,
        payload=RequestPayload(
            title=prompt[:100],
            description=prompt,
            context={},
            attachments=[],
        ),
        metadata=metadata,
    )
    relaunch.transition(RequestState.RECEIVED)
    return relaunch
