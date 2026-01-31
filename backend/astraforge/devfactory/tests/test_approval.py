"""Unit tests for approval gate handler"""

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from astraforge.domain.models.request import Request, RequestPayload
from astraforge.devfactory.approval import ApprovalGateHandler, ApprovalDecision
from astraforge.devfactory.dsl.schemas import (
    PhaseDefinition,
    WorkflowDefaults,
    ApprovalPolicy,
)


class TestApprovalGateHandler:
    """Test approval gate handler"""

    def test_should_require_approval_yolo_mode(self):
        """Test YOLO mode never requires approval"""
        handler = ApprovalGateHandler(repository=Mock(), stream=Mock())

        phase = PhaseDefinition(
            id="prd",
            agent="prd-agent",
            description="Create PRD",
        )

        # YOLO mode = no approval
        assert handler.should_require_approval(phase, "yolo") is False

    def test_should_require_approval_yolo_light_critical(self):
        """Test YOLO_LIGHT mode requires approval for critical steps"""
        handler = ApprovalGateHandler(repository=Mock(), stream=Mock())

        # Critical steps
        critical_phases = ["discovery", "prd", "review", "mr_writer"]
        for phase_id in critical_phases:
            phase = PhaseDefinition(
                id=phase_id,
                agent=f"{phase_id}-agent",
                description=f"{phase_id} phase",
            )
            assert handler.should_require_approval(phase, "yolo_light") is True

        # Non-critical step
        phase = PhaseDefinition(
            id="swe",
            agent="swe-agent",
            description="SWE phase",
        )
        assert handler.should_require_approval(phase, "yolo_light") is False

    def test_should_require_approval_validation_mode(self):
        """Test VALIDATION mode requires approval for all steps"""
        handler = ApprovalGateHandler(repository=Mock(), stream=Mock())

        phase = PhaseDefinition(
            id="swe",
            agent="swe-agent",
            description="SWE phase",
        )

        # VALIDATION mode = always approve
        assert handler.should_require_approval(phase, "validation") is True

    def test_should_require_approval_explicit_override(self):
        """Test explicit requires_approval always wins"""
        handler = ApprovalGateHandler(repository=Mock(), stream=Mock())

        # Explicit true overrides YOLO
        phase = PhaseDefinition(
            id="prd",
            agent="prd-agent",
            description="PRD",
            requires_approval=True,
        )
        assert handler.should_require_approval(phase, "yolo") is True

        # Explicit false overrides VALIDATION
        phase = PhaseDefinition(
            id="prd",
            agent="prd-agent",
            description="PRD",
            requires_approval=False,
        )
        assert handler.should_require_approval(phase, "validation") is False

    def test_record_approval_decision(self):
        """Test recording approval decision"""
        repository = Mock()
        handler = ApprovalGateHandler(repository=repository, stream=Mock())

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={
                "pipeline": {
                    "validation_gates": {
                        "prd": {
                            "status": "pending",
                            "action": None,
                        }
                    }
                }
            },
        )

        decision = ApprovalDecision(
            action="approve",
            user_id="user-1",
            timestamp=datetime.now(timezone.utc),
            comments="Looks good",
        )

        handler.record_approval_decision(request, "prd", decision)

        # Check gate updated
        gate = request.metadata["pipeline"]["validation_gates"]["prd"]
        assert gate["status"] == "decided"
        assert gate["action"] == "approve"
        assert gate["feedback"] == "Looks good"
        assert gate["decided_by"] == "user-1"
        assert gate["decided_at"] is not None

        # Check repository save called
        repository.save.assert_called_once_with(request)

    def test_summarize_outputs(self):
        """Test output summarization"""
        handler = ApprovalGateHandler(repository=Mock(), stream=Mock())

        outputs = {
            "spec.md": {
                "path": ".astraforge/steps/01-intake/spec.md",
                "content": "Long content...",
                "hash": "abc123",
                "size_bytes": 1234,
            },
            "output.json": {
                "path": ".astraforge/steps/01-intake/output.json",
                "content": '{"key": "value"}',
                "hash": "def456",
                "size_bytes": 20,
            },
            "_diff": {
                "path": "git diff",
                "content": "diff content",
                "hash": "ghi789",
                "size_bytes": 100,
            },
        }

        summary = handler._summarize_outputs(outputs)

        # Should include metadata but not content
        assert "spec.md" in summary
        assert summary["spec.md"]["path"] == ".astraforge/steps/01-intake/spec.md"
        assert summary["spec.md"]["size_bytes"] == 1234
        assert summary["spec.md"]["hash"] == "abc123"
        assert "content" not in summary["spec.md"]

        # Should exclude _diff
        assert "_diff" not in summary
