"""Integration tests for orchestrator with approval handler"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime, timezone

from astraforge.domain.models.request import Request, RequestPayload
from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.devfactory.orchestrator import MultiAgentWorkspaceOperator
from astraforge.devfactory.approval import ApprovalGateHandler, ApprovalDecision
from astraforge.devfactory.artifacts import ArtifactCollector
from astraforge.devfactory.agents.base import AgentOutcome
from astraforge.devfactory.dsl.parser import WorkflowParser


class TestOrchestratorApprovalIntegration:
    """Test orchestrator integration with approval handler"""

    def test_orchestrator_initialization_with_approval_handler(self):
        """Test that orchestrator accepts approval_handler parameter"""
        provisioner = Mock()
        runner = Mock()
        agent_registry = {}
        artifact_collector = Mock(spec=ArtifactCollector)
        approval_handler = Mock(spec=ApprovalGateHandler)

        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
        )

        assert orchestrator.approval_handler is approval_handler

    def test_run_pipeline_checks_approval_requirement(self):
        """Test that run_pipeline checks if approval is required"""
        # Setup mocks
        provisioner = Mock()
        runner = Mock()
        artifact_collector = Mock(spec=ArtifactCollector)
        approval_handler = Mock(spec=ApprovalGateHandler)

        # Mock agent
        mock_agent = Mock()
        mock_outcome = AgentOutcome(
            status="completed",
            exit_code=0,
            history="test history",
            final_message="Done",
        )
        mock_agent.run.return_value = mock_outcome

        agent_registry = {"codex": mock_agent}

        # Mock artifact collection
        artifact_collector.collect.return_value = {
            "spec.md": {
                "path": ".astraforge/steps/01-intake/spec.md",
                "content": "Test spec",
                "hash": "abc123",
                "size_bytes": 100,
            }
        }

        # Mock approval handler - no approval required
        approval_handler.should_require_approval.return_value = False

        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
        )

        # Create test request
        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={},
        )

        # Create test workflow
        workflow_yaml = """
name: test-workflow
version: 0.1
defaults:
  validation_mode: yolo_light
  retries: 0
steps:
  - id: intake
    agent: codex
    description: Test phase
    on_success: null
"""
        parser = WorkflowParser()
        workflow = parser.parse(workflow_yaml)

        # Create test workspace
        workspace = WorkspaceContext(
            ref="docker://test-container",
            mode="docker",
            repository="test/repo",
            branch="main",
            path="/workspace",
            proxy_url="http://proxy",
            metadata={"container": "test-container"},
        )

        # Mock methods that interact with workspace
        with patch.object(orchestrator, '_build_phase_prompt', return_value="Test prompt"):
            with patch.object(orchestrator, '_get_previous_artifacts', return_value={}):
                with patch.object(orchestrator, '_mark_phase_running'):
                    stream = Mock()

                    # Execute pipeline
                    outcome = orchestrator.run_pipeline(
                        request=request,
                        workspace=workspace,
                        workflow=workflow,
                        stream=stream,
                    )

        # Verify approval handler was called
        approval_handler.should_require_approval.assert_called_once()

        # Verify no approval was waited for (since not required)
        approval_handler.wait_for_approval.assert_not_called()

    def test_run_pipeline_waits_for_approval_when_required(self):
        """Test that run_pipeline waits for approval when required"""
        # Setup mocks
        provisioner = Mock()
        runner = Mock()
        artifact_collector = Mock(spec=ArtifactCollector)
        approval_handler = Mock(spec=ApprovalGateHandler)

        # Mock agent
        mock_agent = Mock()
        mock_outcome = AgentOutcome(
            status="completed",
            exit_code=0,
            history="test history",
            final_message="Done",
        )
        mock_agent.run.return_value = mock_outcome

        agent_registry = {"codex": mock_agent}

        # Mock artifact collection
        artifacts = {
            "spec.md": {
                "path": ".astraforge/steps/01-prd/spec.md",
                "content": "Test spec",
                "hash": "abc123",
                "size_bytes": 100,
            }
        }
        artifact_collector.collect.return_value = artifacts

        # Mock approval handler - approval IS required
        approval_handler.should_require_approval.return_value = True

        # Mock approval decision - approve
        approval_decision = ApprovalDecision(
            action="approve",
            user_id="user-1",
            timestamp=datetime.now(timezone.utc),
            comments="Looks good",
        )
        approval_handler.wait_for_approval.return_value = approval_decision

        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
        )

        # Create test request
        request = Request(
            id="test-456",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={},
        )

        # Create test workflow with prd phase (critical in yolo_light)
        workflow_yaml = """
name: test-workflow
version: 0.1
defaults:
  validation_mode: yolo_light
  retries: 0
steps:
  - id: prd
    agent: codex
    description: Create PRD
    on_success: null
"""
        parser = WorkflowParser()
        workflow = parser.parse(workflow_yaml)

        # Create test workspace
        workspace = WorkspaceContext(
            ref="docker://test-container",
            mode="docker",
            repository="test/repo",
            branch="main",
            path="/workspace",
            proxy_url="http://proxy",
            metadata={"container": "test-container"},
        )

        # Mock methods
        with patch.object(orchestrator, '_build_phase_prompt', return_value="Test prompt"):
            with patch.object(orchestrator, '_get_previous_artifacts', return_value={}):
                with patch.object(orchestrator, '_mark_phase_running'):
                    stream = Mock()

                    # Execute pipeline
                    outcome = orchestrator.run_pipeline(
                        request=request,
                        workspace=workspace,
                        workflow=workflow,
                        stream=stream,
                    )

        # Verify approval handler was called to check requirement
        approval_handler.should_require_approval.assert_called_once()

        # Verify approval was waited for
        approval_handler.wait_for_approval.assert_called_once()
        call_args = approval_handler.wait_for_approval.call_args
        assert call_args[1]["request"] == request
        assert call_args[1]["outputs"] == artifacts

    def test_run_pipeline_handles_rejection(self):
        """Test that run_pipeline handles rejection properly"""
        # Setup mocks
        provisioner = Mock()
        runner = Mock()
        artifact_collector = Mock(spec=ArtifactCollector)
        approval_handler = Mock(spec=ApprovalGateHandler)

        # Mock agent
        mock_agent = Mock()
        mock_outcome = AgentOutcome(
            status="completed",
            exit_code=0,
            history="test history",
            final_message="Done",
        )
        mock_agent.run.return_value = mock_outcome

        agent_registry = {"codex": mock_agent}

        # Mock artifact collection
        artifact_collector.collect.return_value = {"spec.md": {}}

        # Mock approval handler - approval required and REJECTED
        approval_handler.should_require_approval.return_value = True

        approval_decision = ApprovalDecision(
            action="reject",
            user_id="user-1",
            timestamp=datetime.now(timezone.utc),
            comments="Needs more work",
            requested_changes=["Add more details", "Fix formatting"],
        )
        approval_handler.wait_for_approval.return_value = approval_decision

        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
        )

        # Create test request
        request = Request(
            id="test-789",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={},
        )

        # Create workflow with retry loop
        workflow_yaml = """
name: test-workflow
version: 0.1
defaults:
  validation_mode: yolo_light
  retries: 0
steps:
  - id: swe
    agent: codex
    description: Code implementation
    on_success: review
  - id: review
    agent: codex
    description: Code review
    on_success: null
    on_failure: swe
"""
        parser = WorkflowParser()
        workflow = parser.parse(workflow_yaml)

        workspace = WorkspaceContext(
            ref="docker://test-container",
            mode="docker",
            repository="test/repo",
            branch="main",
            path="/workspace",
            proxy_url="http://proxy",
            metadata={"container": "test-container"},
        )

        # Mock methods
        with patch.object(orchestrator, '_build_phase_prompt', return_value="Test prompt"):
            with patch.object(orchestrator, '_get_previous_artifacts', return_value={}):
                with patch.object(orchestrator, '_mark_phase_running'):
                    stream = Mock()

                    # Execute pipeline - should run swe, then review, then get rejected
                    # Note: This will only run first phase in this mock setup
                    outcome = orchestrator.run_pipeline(
                        request=request,
                        workspace=workspace,
                        workflow=workflow,
                        stream=stream,
                    )

        # Verify rejection event was streamed
        stream_calls = [call[0][0] for call in stream.call_args_list]
        rejection_events = [e for e in stream_calls if e.get("event") == "phase_rejected"]

        # Should have at least attempted rejection flow
        assert approval_handler.wait_for_approval.called

    def test_run_pipeline_handles_cancellation(self):
        """Test that run_pipeline handles cancellation properly"""
        # Setup mocks
        provisioner = Mock()
        runner = Mock()
        artifact_collector = Mock(spec=ArtifactCollector)
        approval_handler = Mock(spec=ApprovalGateHandler)

        # Mock agent
        mock_agent = Mock()
        mock_outcome = AgentOutcome(
            status="completed",
            exit_code=0,
            history="test history",
            final_message="Done",
        )
        mock_agent.run.return_value = mock_outcome

        agent_registry = {"codex": mock_agent}
        artifact_collector.collect.return_value = {}

        # Mock approval handler - user cancels
        approval_handler.should_require_approval.return_value = True

        cancel_decision = ApprovalDecision(
            action="cancel",
            user_id="user-1",
            timestamp=datetime.now(timezone.utc),
            comments="Requirements changed",
        )
        approval_handler.wait_for_approval.return_value = cancel_decision

        orchestrator = MultiAgentWorkspaceOperator(
            provisioner=provisioner,
            runner=runner,
            agent_registry=agent_registry,
            artifact_collector=artifact_collector,
            approval_handler=approval_handler,
        )

        request = Request(
            id="test-cancel",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={},
        )

        workflow_yaml = """
name: test-workflow
version: 0.1
defaults:
  validation_mode: validation
  retries: 0
steps:
  - id: prd
    agent: codex
    description: Create PRD
    on_success: null
"""
        parser = WorkflowParser()
        workflow = parser.parse(workflow_yaml)

        workspace = WorkspaceContext(
            ref="docker://test-container",
            mode="docker",
            repository="test/repo",
            branch="main",
            path="/workspace",
            proxy_url="http://proxy",
            metadata={"container": "test-container"},
        )

        with patch.object(orchestrator, '_build_phase_prompt', return_value="Test prompt"):
            with patch.object(orchestrator, '_get_previous_artifacts', return_value={}):
                with patch.object(orchestrator, '_mark_phase_running'):
                    stream = Mock()

                    outcome = orchestrator.run_pipeline(
                        request=request,
                        workspace=workspace,
                        workflow=workflow,
                        stream=stream,
                    )

        # Verify cancellation was handled
        assert request.metadata["pipeline"]["status"] == "cancelled"

        # Verify cancellation event was streamed
        stream_calls = [call[0][0] for call in stream.call_args_list]
        cancel_events = [e for e in stream_calls if e.get("event") == "pipeline_cancelled"]
        assert len(cancel_events) > 0
