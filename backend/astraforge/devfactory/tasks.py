"""Celery tasks for DevFactory pipeline execution"""

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Dict, Any

from celery import shared_task

from astraforge.domain.models.request import Request, RequestState
from astraforge.bootstrap import container
from astraforge.infrastructure.repositories.db import DjangoRequestRepository
from astraforge.infrastructure.provisioners.docker import DockerProvisioner
from astraforge.infrastructure.provisioners.k8s import KubernetesProvisioner
from astraforge.infrastructure.workspaces.codex import CommandRunner

from .orchestrator import MultiAgentWorkspaceOperator
from .approval import ApprovalGateHandler
from .artifacts import ArtifactCollector
from .agents.codex import CodexAgentWrapper
from .agents.claude_code import ClaudeCodeAgentWrapper
from .dsl.parser import WorkflowParser
from .models import WorkflowTemplate

logger = logging.getLogger(__name__)


def get_provisioner():
    """Get appropriate provisioner based on environment"""
    runtime = os.getenv("WORKSPACE_RUNTIME", "docker")
    if runtime == "kubernetes":
        return KubernetesProvisioner()
    else:
        return DockerProvisioner()


def _normalize_run_log_event(
    event: Dict[str, Any],
    *,
    request_id: str,
    run_id: str | None = None,
) -> Dict[str, Any]:
    payload = dict(event)
    if "type" not in payload and "event" in payload:
        payload["type"] = payload["event"]
    payload.setdefault("request_id", request_id)
    if run_id:
        payload.setdefault("run_id", run_id)
    return payload


def _apply_llm_overrides(workflow, llm_config: Dict[str, Any]) -> None:
    if not isinstance(llm_config, dict):
        return
    provider = (llm_config.get("provider") or "").strip()
    model = (llm_config.get("model") or "").strip()
    reasoning_effort = (llm_config.get("reasoning_effort") or "").strip()
    if not provider and not model and not reasoning_effort:
        return

    if provider:
        workflow.defaults.provider = provider
    if model:
        workflow.defaults.model = model
    if reasoning_effort:
        workflow.defaults.reasoning_effort = reasoning_effort

    for phase in workflow.steps:
        if provider:
            phase.provider = provider
        if model:
            phase.model = model
        if reasoning_effort:
            phase.reasoning_effort = reasoning_effort


@shared_task(bind=True, max_retries=3)
def execute_pipeline_task(self, request_id: str):
    """
    Execute DevFactory pipeline asynchronously.

    This task:
    1. Loads the request and workflow template
    2. Initializes the orchestrator with all dependencies
    3. Executes the pipeline (prepare → run → teardown)
    4. Updates request state on completion/failure
    5. Handles retries on failure

    Args:
        request_id: ID of the request to execute

    Raises:
        Exception: On pipeline execution failure (will trigger retry)
    """
    repository = None
    request = None
    orchestrator = None
    workspace = None

    try:
        # 1. Load request
        repository = DjangoRequestRepository()
        request = repository.get(request_id)

        if not request:
            raise ValueError(f"Request {request_id} not found")

        logger.info(f"Starting pipeline execution for request {request_id}")

        # 2. Load workflow template
        pipeline_metadata = request.metadata.get("pipeline", {})
        workflow_name = pipeline_metadata.get("workflow_template")

        if not workflow_name:
            raise ValueError(f"No workflow_template specified in request {request_id}")

        try:
            template = WorkflowTemplate.objects.get(name=workflow_name, is_active=True)
        except WorkflowTemplate.DoesNotExist:
            raise ValueError(f"Workflow template '{workflow_name}' not found or inactive")

        # 3. Parse workflow
        parser = WorkflowParser()
        workflow = parser.parse(template.template_yaml)
        _apply_llm_overrides(workflow, request.metadata.get("llm", {}))

        logger.info(f"Loaded workflow '{workflow.name}' v{workflow.version} with {len(workflow.steps)} phases")

        # 4. Initialize event streaming + persistent run record
        run_id = str(uuid.uuid4())
        run_log = container.resolve_run_log()
        run_record = {
            "id": run_id,
            "request_id": request.id,
            "status": "running",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "events": [],
            "diff": None,
            "reports": {},
            "artifacts": {},
            "source": "devfactory",
        }
        runs_meta = list(request.metadata.get("runs", []) or [])
        runs_meta.append(run_record)
        request.metadata["runs"] = runs_meta
        repository.save(request)
        max_events = int(os.getenv("RUN_LOG_MAX_EVENTS", "2000"))
        persist_every = int(os.getenv("RUN_LOG_PERSIST_EVERY", "25"))
        pending_events = 0

        # Helper to publish events with request_id
        def publish_event(event: Dict[str, Any]) -> None:
            nonlocal pending_events
            payload = _normalize_run_log_event(event, request_id=request.id, run_id=run_id)
            payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            run_record["events"].append(payload)
            if max_events > 0 and len(run_record["events"]) > max_events:
                run_record["events"] = run_record["events"][-max_events:]
            run_log.publish(request.id, payload)
            pending_events += 1
            event_type = payload.get("type")
            if pending_events >= persist_every or event_type in {
                "phase_completed",
                "phase_failed",
                "phase_rejected",
                "pipeline_completed",
                "pipeline_failed",
                "pipeline_paused",
                "pipeline_cancelled",
            }:
                repository.save(request)
                pending_events = 0

        # 5. Initialize components
        provisioner = get_provisioner()
        runner = CommandRunner(dry_run=False)

        # Get proxy URL from environment
        proxy_url = os.getenv("LLM_PROXY_URL", "http://llm-proxy:8080")

        # 6. Initialize agent registry
        # Codex is production-ready for V1 and delegates to CodexWorkspaceOperator
        # Claude Code, Gemini, and Aider are available but not enabled by default
        agent_registry = {
            "codex": CodexAgentWrapper(runner, proxy_url),
            # Note: Claude Code requires ClaudeCodeWorkspaceOperator (V1.1+)
            # "claude-code": ClaudeCodeAgentWrapper(runner),
            # Note: Gemini and Aider are implemented but not tested in V1
            # Uncomment to enable experimental support:
            # "gemini": GeminiAgentWrapper(runner),
            # "aider": AiderAgentWrapper(runner),
        }

        # 7. Initialize artifact collector
        artifact_collector = ArtifactCollector(runner)

        # 8. Initialize approval handler
        approval_handler = ApprovalGateHandler(
            repository=repository,
            stream=publish_event,
        )

        # 9. Initialize orchestrator
        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
            save_request=repository.save,
        )

        # 10. Execute pipeline
        logger.info(f"Preparing workspace for request {request_id}")
        workspace = orchestrator.prepare(request, stream=publish_event)

        # Save workspace reference for potential resume
        request.metadata["workspace_ref"] = workspace.ref
        repository.save(request)

        logger.info(f"Running pipeline for request {request_id}")
        outcome = orchestrator.run_pipeline(
            request=request,
            workspace=workspace,
            workflow=workflow,
            stream=publish_event,
        )

        # 11. Teardown workspace
        logger.info(f"Tearing down workspace for request {request_id}")
        orchestrator.teardown(workspace)

        # 12. Update request state based on outcome
        if outcome.status == "completed":
            request.transition(RequestState.PATCH_READY)
            logger.info(f"Pipeline completed successfully for request {request_id}")
        elif outcome.status == "cancelled":
            request.transition(RequestState.CANCELLED)
            logger.info(f"Pipeline cancelled for request {request_id}")
        elif outcome.status == "paused":
            # Keep current state, waiting for resume
            logger.info(f"Pipeline paused for request {request_id}")
        else:
            request.transition(RequestState.FAILED)
            logger.error(f"Pipeline failed for request {request_id}")

        run_record["status"] = outcome.status
        run_record["finished_at"] = datetime.now(timezone.utc).isoformat()
        repository.save(request)

        return {
            "request_id": request_id,
            "status": outcome.status,
            "phases_executed": len(outcome.phases),
            "cost_usd": outcome.total_cost_usd,
            "duration_seconds": outcome.total_duration_seconds,
        }

    except Exception as exc:
        logger.error(f"Pipeline execution failed for request {request_id}: {exc}", exc_info=True)

        # Update request state to failed
        if request and repository:
            try:
                if "run_record" in locals():
                    run_record["status"] = "failed"
                    run_record["finished_at"] = datetime.now(timezone.utc).isoformat()
                request.transition(RequestState.FAILED)
                if "pipeline" in request.metadata:
                    request.metadata["pipeline"]["status"] = "failed"
                    request.metadata["pipeline"]["error"] = str(exc)
                repository.save(request)
            except Exception as save_exc:
                logger.error(f"Failed to update request state: {save_exc}", exc_info=True)

        # Cleanup workspace if it exists
        if orchestrator and workspace:
            try:
                orchestrator.teardown(workspace)
            except Exception as cleanup_exc:
                logger.error(f"Failed to cleanup workspace: {cleanup_exc}", exc_info=True)

        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@shared_task(bind=True, max_retries=3)
def resume_pipeline_task(self, request_id: str):
    """
    Resume a paused pipeline from its last completed phase.

    This task continues execution from where it was paused, either at:
    - An approval gate (waiting for user decision)
    - A manual pause point
    - After the last completed phase

    Args:
        request_id: ID of the request to resume

    Raises:
        ValueError: If request not found or not in resumable state
        Exception: On pipeline execution failure (will trigger retry)
    """
    repository = None
    request = None
    orchestrator = None

    try:
        # 1. Load request
        repository = DjangoRequestRepository()
        request = repository.get(request_id)

        if not request:
            raise ValueError(f"Request {request_id} not found")

        logger.info(f"Resuming pipeline for request {request_id}")

        # 2. Check if request is in a resumable state
        pipeline_metadata = request.metadata.get("pipeline", {})
        status = pipeline_metadata.get("status")

        if status not in ["paused", "awaiting_approval"]:
            raise ValueError(
                f"Request {request_id} is not paused (status: {status}). "
                f"Only paused or awaiting_approval pipelines can be resumed."
            )

        # 3. Load workflow template
        workflow_name = pipeline_metadata.get("workflow_template")
        if not workflow_name:
            raise ValueError(f"No workflow_template specified in request {request_id}")

        try:
            template = WorkflowTemplate.objects.get(name=workflow_name, is_active=True)
        except WorkflowTemplate.DoesNotExist:
            raise ValueError(f"Workflow template '{workflow_name}' not found or inactive")

        # 4. Parse workflow
        parser = WorkflowParser()
        workflow = parser.parse(template.template_yaml)
        _apply_llm_overrides(workflow, request.metadata.get("llm", {}))

        logger.info(f"Loaded workflow '{workflow.name}' v{workflow.version}")

        # 5. Find the phase to resume from
        phases = pipeline_metadata.get("phases", [])

        # Find last completed phase
        from_phase_id = None
        for phase in phases:
            if phase.get("status") == "completed":
                # Get the next phase after this one
                phase_idx = workflow.get_phase_index(phase["id"])
                if phase_idx is not None and phase_idx + 1 < len(workflow.steps):
                    from_phase_id = workflow.steps[phase_idx + 1].id
                    break

        # If no completed phases, check for awaiting_approval
        if not from_phase_id:
            for phase in phases:
                if phase.get("status") == "awaiting_approval":
                    from_phase_id = phase["id"]
                    break

        # Fallback: start from first phase
        if not from_phase_id:
            from_phase_id = workflow.steps[0].id
            logger.warning(f"Could not determine resume phase, starting from beginning: {from_phase_id}")

        logger.info(f"Resuming pipeline from phase: {from_phase_id}")

        # 6. Re-initialize provisioner and workspace
        provisioner = get_provisioner()

        # Get workspace reference from metadata
        workspace_ref = request.metadata.get("workspace_ref")
        if not workspace_ref:
            logger.warning("No workspace_ref in metadata, will provision new workspace")
            # Fall back to normal execution
            return execute_pipeline_task(request_id)

        # 7. Reconstruct workspace context
        from astraforge.domain.models.workspace import WorkspaceContext

        workspace = WorkspaceContext(
            ref=workspace_ref,
            mode=provisioner.mode,
            repository=request.repository_link.url if request.repository_link else "",
            branch=f"astraforge/{request_id}",
            path="/workspace",
            proxy_url=os.getenv("LLM_PROXY_URL", "http://localhost:8080"),
            metadata={"container": workspace_ref}
        )

        # 8. Initialize event streaming + persistent run record
        run_id = str(uuid.uuid4())
        run_log = container.resolve_run_log()
        run_record = {
            "id": run_id,
            "request_id": request.id,
            "status": "running",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "events": [],
            "diff": None,
            "reports": {},
            "artifacts": {},
            "source": "devfactory",
        }
        runs_meta = list(request.metadata.get("runs", []) or [])
        runs_meta.append(run_record)
        request.metadata["runs"] = runs_meta
        repository.save(request)
        max_events = int(os.getenv("RUN_LOG_MAX_EVENTS", "2000"))
        persist_every = int(os.getenv("RUN_LOG_PERSIST_EVERY", "25"))
        pending_events = 0

        def publish_event(event: Dict[str, Any]) -> None:
            nonlocal pending_events
            payload = _normalize_run_log_event(event, request_id=request_id, run_id=run_id)
            payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            run_record["events"].append(payload)
            if max_events > 0 and len(run_record["events"]) > max_events:
                run_record["events"] = run_record["events"][-max_events:]
            run_log.publish(request_id, payload)
            pending_events += 1
            event_type = payload.get("type")
            if pending_events >= persist_every or event_type in {
                "phase_completed",
                "phase_failed",
                "phase_rejected",
                "pipeline_completed",
                "pipeline_failed",
                "pipeline_paused",
                "pipeline_cancelled",
            }:
                repository.save(request)
                pending_events = 0

        # 9. Initialize agents, artifacts, approval handler
        runner = CommandRunner()
        llm_proxy_url = os.getenv("LLM_PROXY_URL", "http://localhost:8080")

        # Agent registry (Codex production-ready for V1, others available for testing)
        agent_registry = {
            "codex": CodexAgentWrapper(runner, llm_proxy_url),
            # Note: Claude Code requires ClaudeCodeWorkspaceOperator (V1.1+)
            # "claude-code": ClaudeCodeAgentWrapper(runner),
            # Note: Gemini and Aider are implemented but not tested in V1
            # Uncomment to enable experimental support:
            # "gemini": GeminiAgentWrapper(runner),
            # "aider": AiderAgentWrapper(runner),
        }

        artifact_collector = ArtifactCollector(runner)
        approval_handler = ApprovalGateHandler(repository, publish_event)

        # 10. Initialize orchestrator
        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
            save_request=repository.save,
        )

        logger.info(f"Orchestrator initialized for resume, starting from phase: {from_phase_id}")

        # 11. Update request state
        request.state = RequestState.EXECUTING
        repository.save(request)

        # 12. Run pipeline from the resume point
        outcome = orchestrator.run_pipeline(
            request=request,
            workspace=workspace,
            workflow=workflow,
            stream=publish_event,
            from_phase_id=from_phase_id,  # Resume from here
        )

        logger.info(f"Pipeline resumed successfully for request {request_id}")

        # 13. Update request state based on outcome
        if outcome.status == "completed":
            request.state = RequestState.PATCH_READY
            request.metadata["pipeline"]["status"] = "completed"
        elif outcome.status == "cancelled":
            request.state = RequestState.CANCELLED
            request.metadata["pipeline"]["status"] = "cancelled"
        else:
            request.state = RequestState.FAILED
            request.metadata["pipeline"]["status"] = "failed"

        run_record["status"] = outcome.status
        run_record["finished_at"] = datetime.now(timezone.utc).isoformat()
        repository.save(request)

        # 14. Cleanup (if not keeping workspace alive)
        if not os.getenv("KEEP_WORKSPACE_ALIVE", "0") == "1":
            try:
                orchestrator.teardown(workspace, publish_event)
            except Exception as cleanup_exc:
                logger.warning(f"Cleanup failed: {cleanup_exc}")

        return {
            "request_id": request_id,
            "status": outcome.status,
            "resumed_from": from_phase_id,
            "phases_executed": len(outcome.phases),
        }

    except Exception as exc:
        logger.error(f"Resume pipeline failed for {request_id}: {exc}", exc_info=True)

        # Update request state
        if request and repository:
            if "run_record" in locals():
                run_record["status"] = "failed"
                run_record["finished_at"] = datetime.now(timezone.utc).isoformat()
            request.state = RequestState.FAILED
            if "pipeline" in request.metadata:
                request.metadata["pipeline"]["status"] = "failed"
                request.metadata["pipeline"]["error"] = str(exc)
            repository.save(request)

        # Attempt cleanup
        if orchestrator and 'workspace' in locals():
            try:
                orchestrator.teardown(workspace, lambda e: None)
            except Exception:
                pass

        raise
