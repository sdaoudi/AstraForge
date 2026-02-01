"""Approval gate handler for human validation"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional, Callable, List

from astraforge.domain.models.request import Request
from .dsl.schemas import PhaseDefinition, WorkflowDefaults

logger = logging.getLogger(__name__)


@dataclass
class ApprovalDecision:
    """User decision on approval gate"""

    action: str  # "approve" | "reject" | "request_changes" | "pause" | "cancel"
    user_id: str
    timestamp: datetime
    comments: Optional[str] = None
    requested_changes: Optional[List[str]] = None


class ApprovalGateHandler:
    """
    Manages human approval gates between phases.

    Features:
    - Validation mode logic (YOLO, YOLO_LIGHT, VALIDATION)
    - Timeout policies (pause, auto-approve, auto-reject, escalate)
    - Polling for user decisions
    - Approval tracking in metadata
    """

    def __init__(self, repository, stream: Callable):
        """
        Initialize approval gate handler.

        Args:
            repository: RequestRepository for loading/saving requests
            stream: Callback for streaming events
        """
        self.repository = repository
        self.stream = stream

    def should_require_approval(
        self,
        phase: PhaseDefinition,
        validation_mode: str,
    ) -> bool:
        """
        Determine if phase requires approval based on validation mode.

        Priority (highest to lowest):
        1. Explicit phase.requires_approval (always wins)
        2. Validation mode behavior
        3. Default (False)

        Args:
            phase: PhaseDefinition
            validation_mode: "yolo" | "yolo_light" | "validation"

        Returns:
            True if approval required, False otherwise
        """

        # Priority 1: Explicit step config (highest priority)
        if phase.requires_approval is not None:
            return phase.requires_approval

        # Priority 2: Mode behavior
        if validation_mode == "yolo":
            return False

        elif validation_mode == "yolo_light":
            # Critical steps only
            CRITICAL_STEPS = ["discovery", "prd", "review", "mr_writer"]
            return phase.id in CRITICAL_STEPS

        elif validation_mode == "validation":
            return True

        # Priority 3: Default
        return False

    def wait_for_approval(
        self,
        request: Request,
        phase: PhaseDefinition,
        outputs: dict,
        defaults: WorkflowDefaults,
    ) -> ApprovalDecision:
        """
        Pause execution and wait for user approval.

        Implementation:
        1. Update pipeline metadata with validation_gate status
        2. Publish event to notify frontend
        3. Poll repository for approval decision
        4. Handle timeout based on policy

        Args:
            request: Request with pipeline metadata
            phase: Current phase definition
            outputs: Phase outputs/artifacts
            defaults: Workflow defaults with approval policy

        Returns:
            ApprovalDecision with user action
        """

        timeout_minutes = defaults.approval_policy.timeout_minutes
        timeout_at = datetime.now(timezone.utc) + timedelta(minutes=timeout_minutes)

        # Update validation gate in metadata
        pipeline = request.metadata.get("pipeline", {})
        pipeline["validation_gates"][phase.id] = {
            "phase_id": phase.id,
            "status": "pending",
            "action": None,
            "feedback": None,
            "decided_by": None,
            "decided_at": None,
            "timeout_at": timeout_at.isoformat(),
            "outputs_summary": self._summarize_outputs(outputs),
        }
        request.metadata["pipeline"] = pipeline
        self.repository.save(request)

        # Publish approval_required event
        self.stream({
            "event": "approval_required",
            "request_id": request.id,
            "phase_id": phase.id,
            "phase_name": phase.description,
            "outputs_count": len(outputs),
            "timeout_minutes": timeout_minutes,
            "timeout_at": timeout_at.isoformat(),
        })

        logger.info(
            f"Waiting for approval on phase {phase.id}",
            extra={
                "request_id": request.id,
                "phase_id": phase.id,
                "timeout_minutes": timeout_minutes,
            }
        )

        # Poll for decision
        start_time = time.time()
        poll_interval = 5  # seconds

        while True:
            # Reload request from repository
            request = self.repository.get(request.id)
            pipeline = request.metadata.get("pipeline", {})
            gate = pipeline["validation_gates"].get(phase.id, {})

            # Check if decision made
            if gate.get("action"):
                logger.info(
                    f"Approval decision received: {gate['action']}",
                    extra={
                        "request_id": request.id,
                        "phase_id": phase.id,
                        "action": gate["action"],
                        "decided_by": gate.get("decided_by"),
                    }
                )

                return ApprovalDecision(
                    action=gate["action"],
                    user_id=gate["decided_by"],
                    timestamp=datetime.fromisoformat(gate["decided_at"]),
                    comments=gate.get("feedback"),
                    requested_changes=gate.get("requested_changes"),
                )

            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > timeout_minutes * 60:
                logger.warning(
                    f"Approval timeout reached for phase {phase.id}",
                    extra={
                        "request_id": request.id,
                        "phase_id": phase.id,
                        "elapsed_seconds": elapsed,
                    }
                )
                return self._handle_timeout(request, phase, defaults)

            # Sleep before next poll
            time.sleep(poll_interval)

    def _handle_timeout(
        self,
        request: Request,
        phase: PhaseDefinition,
        defaults: WorkflowDefaults,
    ) -> ApprovalDecision:
        """
        Handle approval gate timeout based on policy.

        Args:
            request: Request
            phase: Current phase
            defaults: Workflow defaults with approval policy

        Returns:
            ApprovalDecision based on timeout policy
        """

        on_timeout = defaults.approval_policy.on_timeout

        # Update gate status
        pipeline = request.metadata.get("pipeline", {})
        gate = pipeline["validation_gates"].get(phase.id, {})
        gate["phase_id"] = phase.id
        gate["status"] = "timeout"
        gate["timeout_action"] = on_timeout
        pipeline["validation_gates"][phase.id] = gate
        request.metadata["pipeline"] = pipeline
        self.repository.save(request)

        self.stream({
            "event": "approval_timeout",
            "request_id": request.id,
            "phase_id": phase.id,
            "action": on_timeout,
        })

        if on_timeout == "auto_approve":
            logger.info(f"Auto-approving phase {phase.id} after timeout")
            return ApprovalDecision(
                action="approve",
                user_id="system",
                timestamp=datetime.now(timezone.utc),
                comments="Auto-approved after timeout",
            )

        elif on_timeout == "auto_reject":
            logger.info(f"Auto-rejecting phase {phase.id} after timeout")
            return ApprovalDecision(
                action="reject",
                user_id="system",
                timestamp=datetime.now(timezone.utc),
                comments="Auto-rejected after timeout",
            )

        elif on_timeout == "pause":
            logger.info(f"Pausing pipeline at phase {phase.id} after timeout")
            return ApprovalDecision(
                action="pause",
                user_id="system",
                timestamp=datetime.now(timezone.utc),
                comments="Paused due to approval timeout",
            )

        elif on_timeout == "escalate":
            # TODO: Send notification to escalation_to user
            logger.info(f"Escalating approval for phase {phase.id}")
            # For now, pause until escalation handled
            return ApprovalDecision(
                action="pause",
                user_id="system",
                timestamp=datetime.now(timezone.utc),
                comments="Escalated to " + defaults.approval_policy.escalation_to,
            )

        else:
            # Default: pause
            return ApprovalDecision(
                action="pause",
                user_id="system",
                timestamp=datetime.now(timezone.utc),
                comments="Paused due to unknown timeout policy",
            )

    def _summarize_outputs(self, outputs: dict) -> dict:
        """Summarize outputs for approval UI"""
        summary = {}
        for filename, artifact in outputs.items():
            if filename == "_diff":
                continue
            summary[filename] = {
                "path": artifact.get("path"),
                "size_bytes": artifact.get("size_bytes"),
                "hash": artifact.get("hash"),
                # Don't include full content (too large)
            }
        return summary

    def record_approval_decision(
        self,
        request: Request,
        phase_id: str,
        decision: ApprovalDecision,
    ):
        """
        Record approval decision in metadata.

        Args:
            request: Request
            phase_id: Phase ID
            decision: ApprovalDecision
        """

        pipeline = request.metadata.get("pipeline", {})
        gate = pipeline["validation_gates"].get(phase_id, {})

        gate["phase_id"] = phase_id
        gate["status"] = "decided"
        gate["action"] = decision.action
        gate["feedback"] = decision.comments
        gate["requested_changes"] = decision.requested_changes
        gate["decided_by"] = decision.user_id
        gate["decided_at"] = decision.timestamp.isoformat()

        pipeline["validation_gates"][phase_id] = gate
        request.metadata["pipeline"] = pipeline

        self.repository.save(request)

        self.stream({
            "event": "approval_decision",
            "request_id": request.id,
            "phase_id": phase_id,
            "action": decision.action,
            "decided_by": decision.user_id,
        })

        logger.info(
            f"Approval decision recorded: {decision.action}",
            extra={
                "request_id": request.id,
                "phase_id": phase_id,
                "action": decision.action,
                "decided_by": decision.user_id,
            }
        )
