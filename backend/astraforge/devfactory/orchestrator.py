"""Multi-agent workspace orchestrator"""

import base64
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, Callable, List, Optional
from urllib.parse import quote, urlparse, urlunparse

from astraforge.domain.models.request import Request
from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.domain.providers.interfaces import Provisioner, WorkspaceOperator
from astraforge.infrastructure.workspaces.codex import CommandRunner
from astraforge.infrastructure.workspaces.repository_utils import normalize_repository_reference
from .agents.base import AgentWrapper, AgentOutcome
from .dsl.parser import WorkflowDefinition
from .state_machine import StateMachine
from .artifacts import ArtifactCollector
from .approval import ApprovalGateHandler
from .workspace_utils import wrap_exec_command

logger = logging.getLogger(__name__)


@dataclass
class PipelineOutcome:
    """Result of pipeline execution"""

    phases: List[AgentOutcome]
    visited_phases: List[str]
    total_cost_usd: float
    total_tokens: int
    total_duration_seconds: int
    status: str  # "completed" | "failed" | "cancelled" | "paused"


class MultiAgentWorkspaceOperator(WorkspaceOperator):
    """
    Orchestrates multiple CLI agents through workflow phases.

    Extends the WorkspaceOperator pattern for multi-agent pipelines:
    - prepare(): Provisions workspace once for entire pipeline
    - run_pipeline(): Executes phases in sequence with state machine
    - teardown(): Cleans up workspace after pipeline

    Features:
    - Non-linear execution with retry loops
    - Artifact collection per phase
    - Cost and metrics tracking
    - Streaming event support
    """

    def __init__(
        self,
        provisioner: Provisioner,
        runner: CommandRunner,
        agent_registry: Dict[str, AgentWrapper],
        artifact_collector: ArtifactCollector,
        approval_handler: ApprovalGateHandler,
        proxy_base_port: int = 5200,
        image: str = None,
        save_request: Callable[[Request], None] | None = None,
    ):
        self.provisioner = provisioner
        self.runner = runner
        self.agents = agent_registry
        self.artifact_collector = artifact_collector
        self.approval_handler = approval_handler
        self.proxy_base_port = proxy_base_port
        self.image = image
        self.save_request = save_request

    def prepare(
        self,
        request: Request,
        *,
        stream: Callable[[dict[str, Any]], None],
    ) -> WorkspaceContext:
        """
        Provision workspace once for entire pipeline.

        Steps:
        1. Spawn Docker/K8s container
        2. Bootstrap environment (proxy, tools)
        3. Clone repository
        4. Create feature branch: astraforge/{request.id}
        5. Create .astraforge/ directory structure
        6. Restore history/files if multi-run

        Args:
            request: Request with project metadata
            stream: Callback for streaming events

        Returns:
            WorkspaceContext with container reference and paths
        """
        stream({"event": "status", "stage": "provisioning", "message": "Provisioning workspace..."})

        project = request.metadata.get("project", {})
        repo_slug = project.get("repository", "unknown-repo")
        branch = project.get("branch", "main")
        feature_branch = f"astraforge/{request.id}"

        # 1. Spawn container/pod
        workspace_ref = self.provisioner.spawn(
            repo=repo_slug.replace("/", "-"),
            toolchain="devfactory"
        )

        mode, identifier = self._parse_ref(workspace_ref)
        image = self.image or getattr(self.provisioner, "image", "astraforge/devfactory:latest")

        stream({
            "event": "status",
            "stage": "provisioning",
            "message": f"Provisioned {mode} workspace {identifier}",
        })

        # 2. Bootstrap container
        if mode == "docker":
            self._bootstrap_docker_container(identifier, image, stream)

        # 3. Start LLM proxy
        proxy_url = self._ensure_proxy(identifier, mode, stream)

        # 4. Get workspace path
        workspace_path = self._workspace_path(identifier, mode)
        self._ensure_workspace_directory(identifier, mode, workspace_path, stream)

        # 5. Clone repository
        workspace_path = self._clone_repository(identifier, mode, project, stream, workspace_path)

        # 6. Create feature branch
        self._create_feature_branch(identifier, mode, workspace_path, feature_branch, stream)

        # 7. Create .astraforge/ structure
        self._ensure_astraforge_directory(identifier, mode, workspace_path, stream)

        # 8. Restore history if multi-run
        self._restore_history_from_metadata(
            identifier, mode, workspace_path,
            request.metadata.get("history_jsonl"),
            stream
        )

        return WorkspaceContext(
            ref=workspace_ref,
            mode=mode,
            repository=repo_slug,
            branch=branch,
            path=workspace_path,
            proxy_url=proxy_url,
            metadata={
                "container": identifier,
                "image": image,
                "feature_branch": feature_branch,
                "base_branch": branch,
            },
        )

    def run_pipeline(
        self,
        request: Request,
        workspace: WorkspaceContext,
        workflow: WorkflowDefinition,
        *,
        stream: Callable[[dict[str, Any]], None],
        from_phase_id: Optional[str] = None,
    ) -> PipelineOutcome:
        """
        Execute multi-phase workflow with state machine.

        Features:
        - Non-linear execution (conditional transitions)
        - Retry loops on failure
        - Artifact collection per phase
        - Cost tracking
        - Resume from specific phase (for paused pipelines)
        - Cancellation support

        Args:
            request: Request with pipeline metadata
            workspace: WorkspaceContext from prepare()
            workflow: WorkflowDefinition from DSL
            stream: Callback for streaming events
            from_phase_id: Optional phase ID to resume from (for paused pipelines)

        Returns:
            PipelineOutcome with execution summary
        """

        # Initialize state machine
        state_machine = StateMachine(workflow, request, stream)

        # Initialize pipeline metadata if not exists
        if "pipeline" not in request.metadata:
            self._init_pipeline_metadata(request, workflow)

        outcomes = []

        # Determine starting phase (resume support)
        if from_phase_id:
            current_phase_id = from_phase_id
            logger.info(f"Resuming pipeline from phase: {from_phase_id}")
            stream({
                "event": "pipeline_resumed",
                "workflow": workflow.name,
                "from_phase": from_phase_id,
            })
        else:
            current_phase_id = workflow.steps[0].id  # Start with first phase
            logger.info(f"Starting pipeline from first phase: {current_phase_id}")
            stream({
                "event": "pipeline_started",
                "workflow": workflow.name,
                "phases_count": len(workflow.steps),
            })

        pipeline_start = time.time()

        while current_phase_id:
            # Get phase definition
            phase = workflow.get_phase(current_phase_id)
            if not phase:
                logger.error(f"Phase {current_phase_id} not found in workflow")
                break

            # Check cancellation signal
            if self._check_cancellation_requested(request):
                stream({"event": "pipeline_cancelled", "phase": current_phase_id})
                break

            # Execute phase
            stream({
                "event": "phase_started",
                "phase_id": phase.id,
                "phase_name": phase.description,
                "agent_runtime": phase.runtime,
                "agent_model": phase.model,
                "message": f"Phase started: {phase.description}",
            })

            try:
                # 1. Execute agent
                outcome = self._execute_phase(request, workspace, phase, outcomes, stream)

                # 2. Collect artifacts
                artifacts = self.artifact_collector.collect(workspace, phase, outcome)

                # 3. Update phase metadata
                self._update_phase_metadata(request, phase, outcome, artifacts)

                # 4. Check if approval required
                if self.approval_handler.should_require_approval(phase, workflow.defaults.validation_mode):
                    stream({
                        "event": "approval_required",
                        "phase_id": phase.id,
                        "phase_name": phase.description,
                        "message": f"Approval required for phase: {phase.description}",
                    })

                    decision = self.approval_handler.wait_for_approval(
                        request=request,
                        phase=phase,
                        outputs=artifacts,
                        defaults=workflow.defaults,
                    )

                    stream({
                        "event": "approval_decision",
                        "phase_id": phase.id,
                        "action": decision.action,
                        "message": f"Approval decision: {decision.action}",
                    })

                    # Handle approval decision
                    if decision.action == "cancel":
                        stream({"event": "pipeline_cancelled", "phase": phase.id, "reason": "User cancelled"})
                        request.metadata["pipeline"]["status"] = "cancelled"
                        self._persist_request(request, context="pipeline_cancelled")
                        break
                    elif decision.action == "pause":
                        stream({"event": "pipeline_paused", "phase": phase.id})
                        request.metadata["pipeline"]["status"] = "paused"
                        self._persist_request(request, context="pipeline_paused")
                        break
                    elif decision.action in ["reject", "request_changes"]:
                        # Inject feedback into outcome for retry
                        outcome.failure_reason = decision.comments or "Changes requested"
                        outcome.status = "rejected"

                        # Update phase metadata with rejection
                        self._update_phase_metadata(request, phase, outcome, artifacts)

                        # State machine will determine retry phase
                        stream({
                            "event": "phase_rejected",
                            "phase_id": phase.id,
                            "feedback": decision.comments,
                            "message": "Phase rejected: changes requested",
                        })

                # 5. Determine next phase (state machine)
                next_phase_id = state_machine.get_next_phase(phase, outcome, artifacts)
                self._persist_request(request, context="phase_completed")

                outcomes.append(outcome)
                current_phase_id = next_phase_id

                stream({
                    "event": "phase_completed",
                    "phase_id": phase.id,
                    "status": outcome.status,
                    "artifacts_count": len(artifacts),
                    "message": f"Phase completed: {phase.description} ({outcome.status})",
                })

            except Exception as exc:
                logger.error(f"Phase {phase.id} failed: {exc}", exc_info=True)
                stream({
                    "event": "phase_failed",
                    "phase_id": phase.id,
                    "error": str(exc),
                    "message": f"Phase failed: {phase.description}",
                })

                self._mark_phase_failed(request, phase, str(exc))
                self._persist_request(request, context="phase_failed")

                # Decide: retry, fail, or escalate
                if phase.retry_count < workflow.defaults.retries:
                    phase.retry_count += 1
                    stream({
                        "event": "phase_retry",
                        "phase_id": phase.id,
                        "attempt": phase.retry_count,
                        "message": f"Retrying phase: {phase.description} (attempt {phase.retry_count})",
                    })
                    # Stay on same phase
                else:
                    # Pipeline failed
                    stream({"event": "pipeline_failed", "phase": phase.id})
                    break

        pipeline_duration = int(time.time() - pipeline_start)

        # Calculate summary
        cost_summary = self._calculate_cost_summary(request)

        stream({
            "event": "pipeline_completed",
            "duration_seconds": pipeline_duration,
            "phases_executed": len(outcomes),
            "cost_usd": cost_summary.get("total_cost_usd", 0),
        })

        # Commit and push changes if pipeline completed successfully
        pipeline_status = request.metadata["pipeline"].get("status", "completed")
        if pipeline_status == "completed":
            self._commit_and_push_changes(request, workspace, workflow, stream)

        return PipelineOutcome(
            phases=outcomes,
            visited_phases=request.metadata["pipeline"]["visited_phases"],
            total_cost_usd=cost_summary.get("total_cost_usd", 0),
            total_tokens=cost_summary.get("total_tokens", 0),
            total_duration_seconds=pipeline_duration,
            status=pipeline_status,
        )

    def _execute_phase(
        self,
        request: Request,
        workspace: WorkspaceContext,
        phase,
        previous_outcomes: List[AgentOutcome],
        stream: Callable,
    ) -> AgentOutcome:
        """Execute single phase with appropriate agent"""

        # 1. Get agent wrapper
        agent = self.agents.get(phase.runtime)
        if not agent:
            raise ValueError(f"Agent runtime '{phase.runtime}' not found in registry")

        # 2. Build prompt from template
        prompt = self._build_phase_prompt(request, workspace, phase, previous_outcomes)

        # 3. Get previous artifacts for context
        previous_artifacts = self._get_previous_artifacts(request, phase)

        # 4. Update phase status to running
        self._mark_phase_running(request, phase)
        self._persist_request(request, context="phase_running")

        def phase_stream(event: dict[str, Any]) -> None:
            payload = dict(event)
            payload.setdefault("phase_id", phase.id)
            payload.setdefault("phase_name", phase.description)
            stream(payload)

        # 5. Execute agent
        phase_start = time.time()
        llm_config = request.metadata.get("llm", {}) if isinstance(request.metadata, dict) else {}
        reasoning_check = None
        if isinstance(llm_config, dict):
            reasoning_check = llm_config.get("reasoning_check")
        outcome = agent.run(
            workspace=workspace,
            prompt=prompt,
            artifacts=previous_artifacts,
            model=phase.model,
            provider=phase.provider,
            reasoning_effort=phase.reasoning_effort,
            reasoning_check=reasoning_check,
            stream=phase_stream,
        )
        phase_duration = int(time.time() - phase_start)

        # 6. Add metrics
        outcome.metrics = outcome.metrics or {}
        outcome.metrics["duration_seconds"] = phase_duration

        return outcome

    def _build_phase_prompt(
        self,
        request: Request,
        workspace: WorkspaceContext,
        phase,
        previous_outcomes: List[AgentOutcome],
    ) -> str:
        """Build prompt from template + context"""

        # Load prompt template
        template = self._load_prompt_template(phase.id)

        # Build context
        context = {
            "user_prompt": request.payload.description,
            "project_readme": self._read_project_file(workspace, "README.md"),
            "previous_artifacts": self._format_previous_artifacts(request, previous_outcomes),
            "phase_instructions": phase.description,
        }

        # Render template
        try:
            return template.format(**context)
        except KeyError as e:
            logger.error(
                f"Template formatting failed for phase {phase.id}: missing variable {e}",
                extra={
                    "phase_id": phase.id,
                    "template": template,
                    "available_context": list(context.keys()),
                    "missing_variable": str(e),
                }
            )
            # Build a minimal prompt with available context
            fallback_prompt = f"""Phase: {phase.description}

User Request: {request.payload.description}

Phase Instructions:
{phase.description}
"""
            if context.get("previous_artifacts"):
                fallback_prompt += f"\n\nPrevious Phase Outputs:\n{context['previous_artifacts']}"

            logger.warning(f"Using fallback prompt for phase {phase.id}")
            return fallback_prompt

    def _load_prompt_template(self, phase_id: str) -> str:
        """Load prompt template for phase"""
        template_path = os.path.join(
            os.path.dirname(__file__),
            "prompts",
            f"{phase_id}.txt"
        )

        if os.path.exists(template_path):
            with open(template_path, "r") as f:
                return f.read()

        # Fallback: generic template
        return "{user_prompt}\n\n{phase_instructions}"

    def _read_project_file(self, workspace: WorkspaceContext, filename: str) -> str:
        """Read file from project root"""
        try:
            identifier = workspace.metadata.get("container")
            mode = workspace.mode
            file_path = f"{workspace.path}/{filename}"

            command = wrap_exec_command(identifier, mode, ["cat", file_path])
            result = self.runner.run(command, allow_failure=True)
            return result.stdout if result.exit_code == 0 else ""
        except Exception:
            return ""

    def _format_previous_artifacts(self, request: Request, previous_outcomes: List[AgentOutcome]) -> str:
        """Format previous artifacts as context"""
        pipeline = request.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        output = []
        for phase_data in phases[-3:]:  # Last 3 phases
            output.append(f"## Phase: {phase_data.get('id')}")
            artifacts = phase_data.get("artifacts", {})
            for name, artifact in artifacts.items():
                if name != "_diff":
                    content = artifact.get("content", "")[:500]  # Truncate
                    output.append(f"### {name}\n{content}\n")

        return "\n".join(output)

    def _get_previous_artifacts(self, request: Request, phase) -> Dict[str, Any]:
        """Get artifacts from previous phases"""
        pipeline = request.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        artifacts = {}
        for phase_data in phases:
            if phase_data.get("status") == "completed":
                phase_artifacts = phase_data.get("artifacts", {})
                artifacts.update(phase_artifacts)

        return artifacts

    def _init_pipeline_metadata(self, request: Request, workflow: WorkflowDefinition):
        """Initialize pipeline metadata structure"""
        request.metadata["pipeline"] = {
            "workflow_template": workflow.name,
            "workflow_version": workflow.version,
            "validation_mode": workflow.defaults.validation_mode,
            "current_phase_id": None,
            "phases": [],
            "visited_phases": [],
            "validation_gates": {},
            "status": "running",
        }

    def _mark_phase_running(self, request: Request, phase):
        """Mark phase as running in metadata"""
        pipeline = request.metadata.get("pipeline", {})
        pipeline["current_phase_id"] = phase.id

        # Add phase record
        phase_record = {
            "id": phase.id,
            "name": phase.description,
            "status": "running",
            "agent_runtime": phase.runtime,
            "agent_model": phase.model,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
            "outcome": {},
            "artifacts": {},
        }
        pipeline.setdefault("phases", []).append(phase_record)
        request.metadata["pipeline"] = pipeline

    def _persist_request(self, request: Request, *, context: str) -> None:
        """Persist request updates when a repository callback is provided."""
        if not self.save_request:
            return
        try:
            self.save_request(request)
        except Exception:
            logger.warning("Failed to persist request during %s", context, exc_info=True)

    def _update_phase_metadata(self, request: Request, phase, outcome: AgentOutcome, artifacts: Dict[str, Any]):
        """Update phase metadata with results"""
        pipeline = request.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        # Find current phase record
        for phase_record in reversed(phases):
            if phase_record["id"] == phase.id and phase_record["status"] == "running":
                phase_record["status"] = "completed"
                phase_record["completed_at"] = datetime.now(timezone.utc).isoformat()
                phase_record["outcome"] = outcome.as_dict()
                phase_record["artifacts"] = artifacts
                phase_record["metrics"] = outcome.metrics
                break

        request.metadata["pipeline"] = pipeline

    def _mark_phase_failed(self, request: Request, phase, error: str):
        """Mark phase as failed"""
        pipeline = request.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        for phase_record in reversed(phases):
            if phase_record["id"] == phase.id and phase_record["status"] == "running":
                phase_record["status"] = "failed"
                phase_record["completed_at"] = datetime.now(timezone.utc).isoformat()
                phase_record["error"] = error
                break

        pipeline["status"] = "failed"
        request.metadata["pipeline"] = pipeline

    def _check_cancellation_requested(self, request: Request) -> bool:
        """Check if cancellation was requested"""
        pipeline = request.metadata.get("pipeline", {})
        return "cancellation" in pipeline

    def _calculate_cost_summary(self, request: Request) -> Dict[str, Any]:
        """Calculate cost summary from all phases"""
        pipeline = request.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        total_tokens = 0
        total_cost = 0.0
        total_duration = 0

        for phase_data in phases:
            metrics = phase_data.get("metrics", {})
            total_tokens += metrics.get("tokens_total", 0)
            total_cost += metrics.get("cost_usd", 0)
            total_duration += metrics.get("duration_seconds", 0)

        return {
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
            "total_duration_seconds": total_duration,
        }

    def _commit_and_push_changes(
        self,
        request: Request,
        workspace: WorkspaceContext,
        workflow,
        stream: Callable
    ):
        """Commit and push all changes to the feature branch"""
        identifier = workspace.metadata.get("container")
        mode = workspace.mode
        workspace_path = workspace.path
        feature_branch = workspace.metadata.get("feature_branch")

        stream({"event": "status", "message": "Committing changes..."})

        # Configure git user (use request sender or default)
        git_config_commands = [
            ["git", "-C", workspace_path, "config", "user.email", request.sender or "devfactory@astraforge.ai"],
            ["git", "-C", workspace_path, "config", "user.name", "DevFactory Pipeline"],
        ]

        for cmd in git_config_commands:
            wrapped_cmd = wrap_exec_command(identifier, mode, cmd)
            self.runner.run(wrapped_cmd, allow_failure=True)

        # Check if there are changes to commit
        status_cmd = wrap_exec_command(identifier, mode, ["git", "-C", workspace_path, "status", "--porcelain"])
        status_result = self.runner.run(status_cmd, allow_failure=True)

        if not status_result.stdout.strip():
            stream({"event": "status", "message": "No changes to commit"})
            return

        # Stage all changes
        add_cmd = wrap_exec_command(identifier, mode, ["git", "-C", workspace_path, "add", "."])
        self.runner.run(add_cmd, allow_failure=False)

        # Create commit message
        commit_message = self._generate_commit_message(request, workflow)

        # Commit changes
        commit_cmd = wrap_exec_command(
            identifier, mode,
            ["git", "-C", workspace_path, "commit", "-m", commit_message]
        )
        self.runner.run(commit_cmd, allow_failure=False)

        stream({"event": "status", "message": f"Changes committed to {feature_branch}"})

        # Push to remote
        push_cmd = wrap_exec_command(
            identifier, mode,
            ["git", "-C", workspace_path, "push", "-u", "origin", feature_branch]
        )

        try:
            self.runner.run(push_cmd, allow_failure=False)
            stream({"event": "status", "message": f"Changes pushed to origin/{feature_branch}"})
        except Exception as exc:
            logger.error(f"Failed to push changes: {exc}")
            stream({"event": "warning", "message": f"Failed to push changes: {exc}"})
            # Don't fail the pipeline if push fails

    def _generate_commit_message(self, request: Request, workflow) -> str:
        """Generate commit message for pipeline changes"""
        pipeline = request.metadata.get("pipeline", {})
        phases_completed = len([p for p in pipeline.get("phases", []) if p.get("status") == "completed"])

        # Create multi-line commit message
        title = f"feat: {request.payload.title[:100]}"
        body = f"""
{request.payload.description[:500]}

Pipeline: {workflow.name} v{workflow.version}
Phases completed: {phases_completed}
Request ID: {request.id}

Co-Authored-By: DevFactory Pipeline <devfactory@astraforge.ai>
"""
        return f"{title}\n{body.strip()}"

    def _ensure_astraforge_directory(self, identifier: str, mode: str, workspace_path: str, stream: Callable):
        """Create .astraforge directory structure"""
        stream({"event": "status", "message": "Creating .astraforge directory..."})

        dirs = [
            f"{workspace_path}/.astraforge",
            f"{workspace_path}/.astraforge/steps",
            f"{workspace_path}/.astraforge/audit",
        ]

        for dir_path in dirs:
            command = wrap_exec_command(identifier, mode, ["mkdir", "-p", dir_path])
            self.runner.run(command)

    def teardown(self, workspace: WorkspaceContext):
        """Cleanup workspace after pipeline"""
        if os.getenv("KEEP_WORKSPACE_ALIVE") == "1":
            return

        identifier = workspace.metadata.get("container")
        mode = workspace.mode

        if mode == "docker":
            self.runner.run(["docker", "rm", "-f", identifier], allow_failure=True)
        elif mode == "k8s":
            namespace = os.getenv("K8S_NAMESPACE", "default")
            self.runner.run(
                ["kubectl", "delete", "pod", identifier, "-n", namespace],
                allow_failure=True
            )

        self.provisioner.cleanup(workspace.ref)

    # Helper methods (delegate to existing CodexWorkspaceOperator patterns)

    def _parse_ref(self, ref: str):
        """Parse workspace reference"""
        parts = ref.split("://")
        return (parts[0], parts[1]) if len(parts) == 2 else ("docker", ref)

    def _bootstrap_docker_container(self, identifier: str, image: str, stream: Callable):
        """Bootstrap Docker container - start container with sleep infinity"""
        stream({"event": "status", "message": f"Bootstrapping container {identifier}..."})

        # Remove existing container if exists
        self.runner.run(
            ["docker", "rm", "-f", identifier],
            allow_failure=True
        )

        # Get network from environment
        network = os.getenv("DEVFACTORY_WORKSPACE_NETWORK") or os.getenv("CODEX_WORKSPACE_NETWORK")

        # Start container
        command = [
            "docker",
            "run",
            "-d",
            "--name",
            identifier,
            *(["--network", network] if network else []),
            "--add-host",
            "host.docker.internal:host-gateway",
            image,
            "sleep",
            "infinity",
        ]

        try:
            self.runner.run(command)
            stream({"event": "status", "message": f"Container {identifier} started successfully"})
        except Exception as exc:
            # If network not found, retry without network
            if network and "network" in str(exc).lower():
                stream({"event": "status", "message": f"Network {network} not found, using default"})
                command_no_network = [c for c in command if c not in ["--network", network]]
                self.runner.run(command_no_network)

    def _ensure_proxy(self, identifier: str, mode: str, stream: Callable) -> str:
        """Ensure LLM proxy is running"""
        return os.getenv("LLM_PROXY_URL", "http://llm-proxy:8080")

    def _workspace_path(self, identifier: str, mode: str) -> str:
        """Get workspace path"""
        return "/workspace"

    def _ensure_workspace_directory(self, identifier: str, mode: str, path: str, stream: Callable):
        """Ensure workspace directory exists"""
        command = wrap_exec_command(identifier, mode, ["mkdir", "-p", path])
        self.runner.run(command)

    def _clone_repository(self, identifier: str, mode: str, project: Dict, stream: Callable, target_path: str) -> str:
        """Clone git repository into workspace"""
        repository = (project.get("repository") or "").strip()
        provider = (project.get("provider") or "").lower()
        access_token = project.get("access_token") or project.get("token")

        # Determine base URL
        default_base = "https://github.com" if provider == "github" else "https://gitlab.com"
        base_url = (project.get("base_url") or default_base).rstrip("/")

        # Construct repo URL
        repository = normalize_repository_reference(repository, base_url)

        repo_lower = repository.lower()
        if repo_lower.startswith(("http://", "https://", "ssh://")) or repository.startswith("git@"):
            repo_url = repository if repository.endswith(".git") else f"{repository}.git"
        elif repository:
            suffix = "" if repository.endswith(".git") else ".git"
            repo_url = f"{base_url}/{repository}{suffix}"
        else:
            stream({"event": "error", "message": "No repository specified"})
            return target_path

        # Add authentication if token provided
        safe_token = None
        redacted_repo_url = repo_url
        if access_token:
            parsed = urlparse(repo_url)
            safe_token = quote(access_token, safe="")
            username = "oauth2" if provider == "gitlab" else "x-access-token"
            authed_netloc = f"{username}:{safe_token}@{parsed.netloc}"
            repo_url = urlunparse(parsed._replace(netloc=authed_netloc))
            redacted_repo_url = urlunparse(parsed._replace(netloc=f"{username}:****@{parsed.netloc}"))

        stream({"event": "status", "message": f"Cloning {redacted_repo_url}..."})

        # Check if repo already exists
        check_repo_cmd = wrap_exec_command(
            identifier, mode,
            ["git", "-C", target_path, "rev-parse", "--is-inside-work-tree"]
        )
        result = self.runner.run(check_repo_cmd, allow_failure=True)
        if result.exit_code == 0:
            stream({"event": "status", "message": f"Repository already exists at {target_path}"})
            return target_path

        # If directory exists but is not a git repo, remove its contents
        check_dir_cmd = wrap_exec_command(identifier, mode, ["test", "-d", target_path])
        dir_result = self.runner.run(check_dir_cmd, allow_failure=True)
        if dir_result.exit_code == 0:
            # Directory exists but is not a git repo - clean up contents
            stream({"event": "status", "message": f"Cleaning up non-git directory at {target_path}..."})
            # Remove contents but not the directory itself (user may not have permission)
            clean_cmd = wrap_exec_command(identifier, mode, ["find", target_path, "-mindepth", "1", "-delete"])
            self.runner.run(clean_cmd, allow_failure=False)

        # Clone repository
        clone_cmd = wrap_exec_command(identifier, mode, ["git", "clone", repo_url, target_path])

        # Pre-compile masking function for efficiency
        import re
        masking_patterns = []
        if access_token:
            # Escape special regex characters and create patterns
            escaped_token = re.escape(access_token)
            masking_patterns.append((re.compile(escaped_token), "****"))
            if safe_token:
                escaped_safe_token = re.escape(safe_token)
                masking_patterns.append((re.compile(escaped_safe_token), "****"))

        def _mask_string(text: str) -> str:
            """Efficiently mask tokens using pre-compiled patterns"""
            for pattern, replacement in masking_patterns:
                text = pattern.sub(replacement, text)
            return text

        def _masked_stream(event: dict[str, Any]) -> None:
            """Mask tokens in stream events"""
            if masking_patterns and isinstance(event, dict):
                masked_event = dict(event)
                if isinstance(masked_event.get("command"), str):
                    masked_event["command"] = _mask_string(masked_event["command"])
                if isinstance(masked_event.get("message"), str):
                    masked_event["message"] = _mask_string(masked_event["message"])
                stream(masked_event)
            else:
                stream(event)

        try:
            self.runner.run(clone_cmd, stream=_masked_stream, allow_failure=False)
            stream({"event": "status", "message": f"Repository cloned successfully to {target_path}"})
        except Exception as exc:
            # Mask tokens in error messages
            error_msg = _mask_string(str(exc)) if masking_patterns else str(exc)
            stream({"event": "error", "message": f"Failed to clone repository: {error_msg}"})
            raise

        return target_path

    def _create_feature_branch(self, identifier: str, mode: str, workspace_path: str, branch: str, stream: Callable):
        """Create feature branch"""
        stream({"event": "status", "message": f"Creating branch {branch}..."})

        # First check if branch already exists
        check_branch_cmd = wrap_exec_command(
            identifier, mode,
            ["git", "-C", workspace_path, "rev-parse", "--verify", branch]
        )
        branch_exists = self.runner.run(check_branch_cmd, allow_failure=True)

        if branch_exists.exit_code == 0:
            # Branch exists, just check it out
            stream({"event": "status", "message": f"Branch {branch} already exists, checking out..."})
            checkout_cmd = wrap_exec_command(
                identifier, mode,
                ["git", "-C", workspace_path, "checkout", branch]
            )
            result = self.runner.run(checkout_cmd, allow_failure=True)
            if result.exit_code != 0:
                logger.warning(f"Failed to checkout existing branch {branch}: {result.stderr}")
                stream({"event": "warning", "message": f"Failed to checkout branch {branch}"})
        else:
            # Branch doesn't exist, create it
            create_cmd = wrap_exec_command(
                identifier, mode,
                ["git", "-C", workspace_path, "checkout", "-b", branch]
            )
            result = self.runner.run(create_cmd, allow_failure=True)
            if result.exit_code != 0:
                logger.error(f"Failed to create branch {branch}: {result.stderr}")
                stream({"event": "error", "message": f"Failed to create branch {branch}: {result.stderr}"})
                raise RuntimeError(f"Failed to create feature branch {branch}")

        stream({"event": "status", "message": f"Branch {branch} ready"})

    def _restore_history_from_metadata(self, identifier: str, mode: str, workspace_path: str, history: str, stream: Callable):
        """Restore conversation history from previous pipeline run"""
        if not history:
            return

        stream({"event": "status", "message": "Restoring conversation history from previous run..."})

        # Encode history content to base64 for safe shell transmission
        encoded = base64.b64encode(history.encode("utf-8")).decode("ascii")

        # Create .astraforge directory and restore history
        script = (
            f"mkdir -p {workspace_path}/.astraforge && "
            f"echo '{encoded}' | base64 -d > {workspace_path}/.astraforge/history.jsonl"
        )

        command = wrap_exec_command(identifier, mode, ["sh", "-c", script])
        self.runner.run(command, allow_failure=True)

        stream({"event": "status", "message": "History restored successfully"})
