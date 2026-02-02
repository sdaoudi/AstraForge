"""REST API views for DevFactory"""

import logging
from datetime import datetime, timezone
from django.conf import settings
from django.core.paginator import Paginator, EmptyPage
from django.db import transaction
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from astraforge.domain.models.request import Request, RequestPayload, RequestState
from .models import WorkflowTemplate
from .relaunch import build_relaunch_request
from .serializers import (
    WorkflowTemplateSerializer,
    PipelineStatusSerializer,
    CreatePipelineSerializer,
    ApprovalDecisionSerializer,
    CancellationRequestSerializer,
    PipelineSummarySerializer,
)

logger = logging.getLogger(__name__)


class WorkflowTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API for workflow templates.

    Endpoints:
    - GET /api/devfactory/workflows/ - List available templates
    - GET /api/devfactory/workflows/{id}/ - Get template details
    """

    queryset = WorkflowTemplate.objects.filter(is_active=True)
    serializer_class = WorkflowTemplateSerializer
    permission_classes = [AllowAny]

    def list(self, request):
        """List all active workflow templates"""
        templates = self.get_queryset()
        serializer = self.get_serializer(templates, many=True)
        return Response(serializer.data)

    def retrieve(self, request, pk=None):
        """Get template by ID"""
        try:
            template = self.get_queryset().get(pk=pk)
            serializer = self.get_serializer(template)
            return Response(serializer.data)
        except WorkflowTemplate.DoesNotExist:
            return Response(
                {"error": "Template not found"},
                status=status.HTTP_404_NOT_FOUND
            )


class PipelineViewSet(viewsets.ViewSet):
    """
    API for pipeline management.

    Endpoints:
    - POST /api/devfactory/pipelines/ - Create new pipeline
    - GET /api/devfactory/pipelines/{request_id}/ - Get pipeline status
    - POST /api/devfactory/pipelines/{request_id}/approve/{phase_id}/ - Approve phase
    - POST /api/devfactory/pipelines/{request_id}/cancel/ - Cancel pipeline
    """

    permission_classes = [AllowAny]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # TODO: Inject repository via dependency injection
        from astraforge.infrastructure.repositories.db import DjangoRequestRepository
        self.repository = DjangoRequestRepository()

    def list(self, request):
        """
        List all pipelines for the current user in accessible workspaces.

        Supports filtering by status, workflow_template, workspace_uid, and date range.
        """
        try:
            # Get allowed workspace UIDs for user
            from astraforge.accounts.models import Workspace
            from astraforge.requests.models import RequestRecord

            allowed_uids = Workspace.allowed_uids_for_user(request.user)
            if not allowed_uids:
                return Response({
                    "pipelines": [],
                    "total": 0,
                    "message": "No accessible workspaces"
                })

            # Get all DevFactory requests in accessible workspaces
            queryset = RequestRecord.objects.filter(
                source="devfactory",
                tenant_id__in=allowed_uids
            )

            # Optional: Filter by specific workspace
            workspace_filter = request.query_params.get("workspace_uid")
            if workspace_filter:
                if workspace_filter not in allowed_uids:
                    from rest_framework.exceptions import PermissionDenied
                    raise PermissionDenied("You do not have access to this workspace.")
                queryset = queryset.filter(tenant_id=workspace_filter)

            # Apply filters if provided
            status_filter = request.query_params.get("status")
            if status_filter:
                queryset = queryset.filter(state=status_filter)

            workflow_filter = request.query_params.get("workflow_template")
            if workflow_filter:
                queryset = queryset.filter(metadata__pipeline__workflow_template=workflow_filter)

            # Order by creation date (newest first)
            queryset = queryset.order_by("-created_at")

            # Pagination with validation
            try:
                page_number = int(request.query_params.get("page", 1))
                page_size = int(request.query_params.get("page_size", 50))

                # Validate pagination parameters
                if page_number < 1:
                    page_number = 1
                if page_size < 1 or page_size > 100:
                    page_size = min(max(page_size, 1), 100)

            except (ValueError, TypeError):
                page_number = 1
                page_size = 50

            # Use Django Paginator for efficient pagination
            paginator = Paginator(queryset, page_size)
            try:
                page_obj = paginator.page(page_number)
            except EmptyPage:
                # If page is out of range, return last page
                page_obj = paginator.page(paginator.num_pages) if paginator.num_pages > 0 else paginator.page(1)

            total = paginator.count
            records = page_obj.object_list

            # Build pipeline list items
            pipelines = []
            for record in records:
                pipeline = record.metadata.get("pipeline", {})
                phases = pipeline.get("phases", [])

                # Calculate summary
                completed_phases = sum(1 for p in phases if p.get("status") == "completed")

                # Calculate duration
                started_at = None
                for phase in phases:
                    if phase.get("started_at"):
                        started_at = phase["started_at"]
                        break

                duration_seconds = 0
                if started_at:
                    if pipeline.get("status") in ["completed", "failed", "cancelled"]:
                        completed_phases_list = [p for p in phases if p.get("completed_at")]
                        if completed_phases_list:
                            last_completed = max(completed_phases_list, key=lambda p: p["completed_at"])
                            started = datetime.fromisoformat(started_at)
                            ended = datetime.fromisoformat(last_completed["completed_at"])
                            duration_seconds = int((ended - started).total_seconds())
                    else:
                        started = datetime.fromisoformat(started_at)
                        duration_seconds = int((datetime.now(timezone.utc) - started).total_seconds())

                # Calculate cost
                cost_usd = sum(p.get("metrics", {}).get("cost_usd", 0) for p in phases)

                # Check if awaiting approval
                awaiting_approval = any(p.get("status") == "awaiting_approval" for p in phases)

                pipelines.append({
                    "request_id": record.id,
                    "workflow_template": pipeline.get("workflow_template", "unknown"),
                    "status": pipeline.get("status", "pending"),
                    "prompt": record.payload.get("description", "")[:200],
                    "summary": {
                        "phases_completed": completed_phases,
                        "phases_total": len(phases),
                        "duration_seconds": duration_seconds,
                        "cost_usd": cost_usd,
                        "awaiting_approval": awaiting_approval,
                    },
                    "created_at": record.created_at.isoformat(),
                    "updated_at": record.updated_at.isoformat(),
                })

            return Response({
                "pipelines": pipelines,
                "total": total,
                "page": page_obj.number,
                "page_size": page_size,
                "num_pages": paginator.num_pages,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
            })

        except Exception as e:
            logger.error(f"Failed to list pipelines: {e}")
            return Response({
                "pipelines": [],
                "total": 0,
                "error": str(e),
            })

    def create(self, request):
        """
        Create new pipeline request.

        Body:
        {
            "workflow_template": "feature-simple",
            "prompt": "Add user authentication",
            "validation_mode": "yolo_light",
            "project_repository": "owner/repo",
            "project_branch": "main",
            "workspace_uid": "abc123",  # Optional, defaults to user's default workspace
            "attachments": [],
            "llm_provider": "openai",  # Optional overrides
            "llm_model": "gpt-4o",
            "reasoning_effort": "high",
            "reasoning_check": true
        }
        """
        serializer = CreatePipelineSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data

        # Resolve workspace for user (enforce workspace scoping)
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        try:
            workspace = Workspace.resolve_for_user(
                request.user,
                preferred_uid=data.get("workspace_uid")
            )
        except PermissionError as e:
            raise PermissionDenied(str(e))

        # Look up RepositoryLink to get access token
        from astraforge.integrations.models import RepositoryLink
        repo_url = data["project_repository"]

        # Extract repository path from URL (e.g., "https://github.com/user/repo.git" -> "user/repo")
        repo_path = repo_url.replace("https://", "").replace("http://", "")
        if ".git" in repo_path:
            repo_path = repo_path.split(".git")[0]
        # Remove domain (github.com, gitlab.com, etc.)
        if "/" in repo_path:
            repo_path = "/".join(repo_path.split("/")[1:])

        # Find matching RepositoryLink by workspace and repository path
        repo_link = None
        try:
            repo_link = RepositoryLink.objects.filter(
                workspace=workspace,
                repository__icontains=repo_path
            ).first()
        except Exception as e:
            logger.warning(f"Could not find RepositoryLink for {repo_path}: {e}")

        # Build project metadata with access token if available
        project_metadata = {
            "repository": data["project_repository"],
            "branch": data.get("project_branch", "main"),
        }

        if repo_link:
            project_metadata["access_token"] = repo_link.access_token
            project_metadata["provider"] = repo_link.provider
            if repo_link.base_url:
                project_metadata["base_url"] = repo_link.base_url

        llm_provider = (data.get("llm_provider") or "").strip().lower()
        llm_model = (data.get("llm_model") or "").strip()
        reasoning_effort = (data.get("reasoning_effort") or "").strip().lower()
        reasoning_check = data.get("reasoning_check")
        llm_config: dict[str, object] = {}
        if llm_provider:
            llm_config["provider"] = llm_provider
        if llm_model:
            llm_config["model"] = llm_model
        if reasoning_effort:
            llm_config["reasoning_effort"] = reasoning_effort
        if reasoning_check is not None:
            llm_config["reasoning_check"] = reasoning_check

        # Create request with workspace.uid as tenant_id
        req = Request(
            id=self._generate_id(),
            user_id=request.user.id,
            tenant_id=workspace.uid,  # Use workspace UID for scoping
            source="devfactory",
            sender=request.user.email,
            payload=RequestPayload(
                title=data["prompt"][:100],
                description=data["prompt"],
                context={},
                attachments=[]
            ),
            metadata={
                "project": project_metadata,
                "pipeline": {
                    "workflow_template": data["workflow_template"],
                    "workflow_version": "0.1",
                    "validation_mode": data.get("validation_mode", "yolo_light"),
                    "current_phase_id": None,
                    "phases": [],
                    "visited_phases": [],
                    "validation_gates": {},
                    "status": "pending",
                },
                **({"llm": llm_config} if llm_config else {}),
            },
        )

        req.transition(RequestState.RECEIVED)
        self.repository.save(req)

        # Queue Celery task to execute pipeline after commit
        from .tasks import execute_pipeline_task

        def queue_pipeline():
            execute_pipeline_task.delay(req.id)
            logger.info(f"Pipeline {req.id} queued for execution in workspace {workspace.uid}")

        transaction.on_commit(queue_pipeline)

        return Response(
            {
                "request_id": req.id,
                "workflow_template": data["workflow_template"],
                "validation_mode": data.get("validation_mode", "yolo_light"),
                "workspace_uid": workspace.uid,
                "status": "queued",
            },
            status=status.HTTP_201_CREATED
        )

    def retrieve(self, request, pk=None):
        """
        Get pipeline status.

        Returns pipeline metadata with phases, artifacts, and approval gates.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        pipeline = req.metadata.get("pipeline", {})

        # Build summary
        phases = pipeline.get("phases", [])
        completed_phases = sum(1 for p in phases if p.get("status") == "completed")

        # Check if awaiting approval
        validation_gates = pipeline.get("validation_gates", {})
        awaiting_approval = any(
            gate.get("status") == "pending"
            for gate in validation_gates.values()
        )

        # Get started_at from first phase
        started_at = None
        if phases:
            started_at = phases[0].get("started_at")

        # Calculate duration
        duration_seconds = None
        if started_at:
            if pipeline.get("status") in ["completed", "failed", "cancelled"]:
                # Find last phase completion
                completed_phases_list = [p for p in phases if p.get("completed_at")]
                if completed_phases_list:
                    last_completed = max(
                        completed_phases_list,
                        key=lambda p: p["completed_at"]
                    )
                    started = datetime.fromisoformat(started_at)
                    ended = datetime.fromisoformat(last_completed["completed_at"])
                    duration_seconds = int((ended - started).total_seconds())
            else:
                # Still running
                started = datetime.fromisoformat(started_at)
                duration_seconds = int((datetime.now(timezone.utc) - started).total_seconds())

        # Calculate cost
        cost_usd = sum(
            p.get("metrics", {}).get("cost_usd", 0)
            for p in phases
        )

        summary = PipelineSummarySerializer({
            "request_id": req.id,
            "workflow_template": pipeline.get("workflow_template", "unknown"),
            "status": pipeline.get("status", "unknown"),
            "current_phase": pipeline.get("current_phase_id"),
            "phases_completed": completed_phases,
            "phases_total": len(phases),
            "started_at": started_at,
            "duration_seconds": duration_seconds,
            "cost_usd": cost_usd,
            "awaiting_approval": awaiting_approval,
        })

        # Load workflow definition for graph visualization
        workflow_definition = None
        try:
            from .dsl.parser import WorkflowParser
            workflow_template_name = pipeline.get("workflow_template", "feature-simple")

            # Load template from database
            template = WorkflowTemplate.objects.get(name=workflow_template_name, is_active=True)

            # Parse YAML to get workflow definition
            parser = WorkflowParser()
            workflow = parser.parse(template.template_yaml)

            workflow_definition = {
                "name": workflow.name,
                "version": workflow.version,
                "steps": [
                    {
                        "id": step.id,
                        "name": step.name,
                        "depends_on": step.depends_on,
                        "on_success": step.on_success,
                        "on_failure": step.on_failure,
                    }
                    for step in workflow.steps
                ],
            }
        except Exception as e:
            logger.warning(f"Failed to load workflow definition: {e}")

        pipeline_data = PipelineStatusSerializer(pipeline).data
        pipeline_data["workflow_definition"] = workflow_definition

        return Response({
            "summary": summary.data,
            "pipeline": pipeline_data,
        })

    @action(detail=True, methods=["post"], url_path="approve/(?P<phase_id>[^/.]+)")
    def approve(self, request, pk=None, phase_id=None):
        """
        Submit approval decision for a phase.

        Body:
        {
            "action": "approve" | "reject" | "request_changes" | "pause" | "cancel",
            "feedback": "Optional comments",
            "requested_changes": ["Change 1", "Change 2"]
        }
        """
        serializer = ApprovalDecisionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        data = serializer.validated_data
        pipeline = req.metadata.get("pipeline", {})

        # Validate phase exists and is awaiting approval
        validation_gates = pipeline.get("validation_gates", {})
        if phase_id not in validation_gates:
            return Response(
                {"error": f"Phase {phase_id} does not have an approval gate"},
                status=status.HTTP_400_BAD_REQUEST
            )

        gate = validation_gates[phase_id]
        if gate.get("status") != "pending":
            return Response(
                {"error": f"Phase {phase_id} is not awaiting approval"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update validation gate
        gate["status"] = "decided"
        gate["action"] = data["action"]
        gate["feedback"] = data.get("feedback")
        gate["requested_changes"] = data.get("requested_changes")
        gate["decided_by"] = request.user.id
        gate["decided_at"] = datetime.now(timezone.utc).isoformat()

        validation_gates[phase_id] = gate
        pipeline["validation_gates"] = validation_gates
        req.metadata["pipeline"] = pipeline

        self.repository.save(req)

        logger.info(
            f"Approval decision recorded: {data['action']}",
            extra={
                "request_id": req.id,
                "phase_id": phase_id,
                "action": data["action"],
                "user_id": request.user.id,
            }
        )

        return Response({
            "status": "ok",
            "phase_id": phase_id,
            "action": data["action"],
        })

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """
        Cancel running pipeline.

        Body:
        {
            "reason": "Requirements changed",
            "rollback_uncommitted_changes": true,
            "preserve_artifacts": true
        }
        """
        serializer = CancellationRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        data = serializer.validated_data
        pipeline = req.metadata.get("pipeline", {})

        # Set cancellation flag
        pipeline["cancellation"] = {
            "cancelled_by": request.user.id,
            "cancelled_at": datetime.now(timezone.utc).isoformat(),
            "cancelled_from_phase": pipeline.get("current_phase_id"),
            "reason": data.get("reason"),
            "rollback_policy": {
                "revert_uncommitted_changes": data.get("rollback_uncommitted_changes", True),
                "preserve_artifacts": data.get("preserve_artifacts", True),
            },
        }
        pipeline["status"] = "cancelling"

        req.metadata["pipeline"] = pipeline
        self.repository.save(req)

        logger.info(
            "Pipeline cancellation requested",
            extra={
                "request_id": req.id,
                "user_id": request.user.id,
                "reason": data.get("reason"),
            }
        )

        return Response({
            "status": "cancellation_requested",
            "request_id": req.id,
        })

    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        """
        Start or resume pipeline execution.

        For paused pipelines, this resumes execution from the paused phase.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        pipeline = req.metadata.get("pipeline", {})
        current_status = pipeline.get("status")

        if current_status == "running":
            return Response(
                {"error": "Pipeline is already running"},
                status=status.HTTP_400_BAD_REQUEST
            )

        if current_status in ["completed", "failed", "cancelled"]:
            return Response(
                {"error": f"Cannot restart pipeline with status: {current_status}"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Queue or resume pipeline
        from .tasks import execute_pipeline_task

        if current_status == "paused":
            # Resume from paused state
            pipeline["status"] = "running"
            req.metadata["pipeline"] = pipeline
            self.repository.save(req)

            # Resume task
            from .tasks import resume_pipeline_task
            resume_pipeline_task.delay(req.id)

            logger.info(f"Pipeline {req.id} resumed")
            return Response({"status": "resumed", "request_id": req.id})
        else:
            # Start new execution
            pipeline["status"] = "running"
            req.metadata["pipeline"] = pipeline
            self.repository.save(req)

            execute_pipeline_task.delay(req.id)

            logger.info(f"Pipeline {req.id} started")
            return Response({"status": "started", "request_id": req.id})

    @action(detail=True, methods=["post"])
    def relaunch(self, request, pk=None):
        """
        Relaunch a pipeline from the beginning using the same prompt and settings.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            source = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if source.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        try:
            relaunch_request = build_relaunch_request(
                source,
                new_id=self._generate_id(),
                user_id=request.user.id,
                sender=request.user.email,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        self.repository.save(relaunch_request)

        from .tasks import execute_pipeline_task

        def queue_pipeline():
            execute_pipeline_task.delay(relaunch_request.id)
            logger.info(
                "Pipeline %s relaunched from %s",
                relaunch_request.id,
                source.id,
            )

        transaction.on_commit(queue_pipeline)

        pipeline = relaunch_request.metadata.get("pipeline", {})

        return Response(
            {
                "request_id": relaunch_request.id,
                "workflow_template": pipeline.get("workflow_template", "unknown"),
                "validation_mode": pipeline.get("validation_mode", "yolo_light"),
                "workspace_uid": relaunch_request.tenant_id,
                "status": "queued",
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def pause(self, request, pk=None):
        """
        Pause pipeline execution.

        Sets a flag that will be checked between phases to pause execution.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        pipeline = req.metadata.get("pipeline", {})

        if pipeline.get("status") != "running":
            return Response(
                {"error": "Pipeline is not running"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Set pause flag
        pipeline["pause_requested"] = True
        pipeline["pause_requested_by"] = request.user.id
        pipeline["pause_requested_at"] = datetime.now(timezone.utc).isoformat()

        req.metadata["pipeline"] = pipeline
        self.repository.save(req)

        logger.info(f"Pipeline {req.id} pause requested")

        return Response({
            "status": "pause_requested",
            "request_id": req.id,
        })

    @action(detail=True, methods=["get"], url_path="artifacts")
    def list_artifacts(self, request, pk=None):
        """
        List all artifacts generated by the pipeline.

        Returns structured list of artifacts from all phases.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        pipeline = req.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        artifacts = []
        include_content = request.query_params.get("include_content") in {"1", "true", "True"}
        for phase in phases:
            phase_artifacts = phase.get("artifacts", {})
            for artifact_key, artifact_value in phase_artifacts.items():
                path, content, size_bytes = self._normalize_artifact_value(artifact_key, artifact_value)
                artifact_entry = {
                    "phase_id": phase["id"],
                    "phase_name": phase.get("name", phase["id"]),
                    "artifact_key": artifact_key,
                    "path": path,
                    "type": self._get_artifact_type(path),
                }
                if size_bytes is not None:
                    artifact_entry["size_bytes"] = size_bytes
                if include_content and content is not None:
                    artifact_entry["content"] = content
                artifacts.append(artifact_entry)

        return Response({
            "request_id": req.id,
            "artifacts": artifacts,
            "total": len(artifacts),
        })

    @action(detail=True, methods=["get"], url_path="diff")
    def get_diff(self, request, pk=None):
        """
        Get cumulative diff for the pipeline.

        Returns the git diff showing all changes made during execution.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        # Get execution metadata
        execution = req.metadata.get("execution", {})

        # Diff is stored in execution metadata
        diff = execution.get("diff", "")

        return Response({
            "request_id": req.id,
            "diff": diff,
            "diff_stats": self._calculate_diff_stats(diff),
        })

    @action(detail=True, methods=["get"], url_path="metrics")
    def get_metrics(self, request, pk=None):
        """
        Get detailed metrics for the pipeline.

        Returns costs, durations, and performance metrics per phase.
        """
        # Check workspace access
        from astraforge.accounts.models import Workspace
        from rest_framework.exceptions import PermissionDenied

        allowed_uids = Workspace.allowed_uids_for_user(request.user)

        try:
            req = self.repository.get(pk)
        except Exception:
            return Response(
                {"error": "Pipeline not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Verify user has access to this pipeline's workspace
        if req.tenant_id not in allowed_uids:
            raise PermissionDenied("You do not have access to this workspace.")

        pipeline = req.metadata.get("pipeline", {})
        phases = pipeline.get("phases", [])

        # Aggregate metrics
        total_cost_usd = 0
        total_duration_seconds = 0
        total_tokens = 0

        phase_metrics = []

        for phase in phases:
            metrics = phase.get("metrics", {})
            phase_cost = metrics.get("cost_usd", 0)
            phase_duration = metrics.get("ai_wall_time_seconds", 0)
            phase_tokens = metrics.get("tokens_total", 0)

            total_cost_usd += phase_cost
            total_duration_seconds += phase_duration
            total_tokens += phase_tokens

            phase_metrics.append({
                "phase_id": phase["id"],
                "phase_name": phase.get("name", phase["id"]),
                "status": phase.get("status"),
                "cost_usd": phase_cost,
                "duration_seconds": phase_duration,
                "tokens": phase_tokens,
                "started_at": phase.get("started_at"),
                "completed_at": phase.get("completed_at"),
            })

        # Calculate ROI based on configurable human cost
        human_cost_per_hour = getattr(settings, "DEVFACTORY_HUMAN_COST_PER_HOUR", 50.0)
        human_cost_estimate = total_duration_seconds / 3600 * human_cost_per_hour
        roi_ratio = human_cost_estimate / total_cost_usd if total_cost_usd > 0 else 0

        return Response({
            "request_id": req.id,
            "total_cost_usd": round(total_cost_usd, 4),
            "total_duration_seconds": total_duration_seconds,
            "total_tokens": total_tokens,
            "human_cost_estimate_usd": round(human_cost_estimate, 2),
            "roi_ratio": round(roi_ratio, 1),
            "phases": phase_metrics,
        })

    def _get_artifact_type(self, path):
        """Infer artifact type from path"""
        if not isinstance(path, str):
            return "unknown"
        if path.endswith(".json"):
            return "json"
        elif path.endswith(".md"):
            return "markdown"
        elif path.endswith(".yaml") or path.endswith(".yml"):
            return "yaml"
        elif path.endswith(".diff"):
            return "diff"
        elif path.endswith(".txt"):
            return "text"
        else:
            return "unknown"

    def _normalize_artifact_value(self, artifact_key, artifact_value):
        """Normalize artifact metadata to path/content/size tuple."""
        if isinstance(artifact_value, dict):
            path = artifact_value.get("path") or artifact_value.get("uri") or artifact_key
            content = artifact_value.get("content")
            size_bytes = artifact_value.get("size_bytes")
            return path, content, size_bytes

        if artifact_value is None:
            return artifact_key, None, None

        if isinstance(artifact_value, str):
            return artifact_value, None, None

        return str(artifact_value), None, None

    def _calculate_diff_stats(self, diff):
        """Calculate diff statistics"""
        if not diff:
            return {"additions": 0, "deletions": 0, "files_changed": 0}

        lines = diff.split("\n")
        additions = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
        deletions = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
        files_changed = sum(1 for line in lines if line.startswith("diff --git"))

        return {
            "additions": additions,
            "deletions": deletions,
            "files_changed": files_changed,
        }

    def _generate_id(self):
        """Generate unique ID for request"""
        import uuid
        return str(uuid.uuid4())
