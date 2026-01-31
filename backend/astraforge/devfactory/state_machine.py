"""State machine for phase transitions"""

import logging
from typing import Optional, Dict, Any, Callable

from astraforge.domain.models.request import Request
from .dsl.parser import WorkflowDefinition
from .dsl.schemas import PhaseDefinition, FailureCondition
from .agents.base import AgentOutcome

logger = logging.getLogger(__name__)


class StateMachine:
    """
    Manages phase transitions with conditional logic.

    Supports non-linear workflows with retry loops based on
    failure conditions (e.g., CI → SWE, QA → SWE).
    """

    def __init__(
        self,
        workflow: WorkflowDefinition,
        request: Request,
        stream: Callable,
    ):
        self.workflow = workflow
        self.request = request
        self.stream = stream
        self.phase_dict = {p.id: p for p in workflow.steps}

    def get_next_phase(
        self,
        phase: PhaseDefinition,
        outcome: AgentOutcome,
        artifacts: Dict[str, Any],
    ) -> Optional[str]:
        """
        Determine next phase based on state machine transitions.

        Logic:
        1. Track visited phases for loop detection
        2. If failure_condition defined, evaluate it
        3. If condition met, return on_failure (retry loop)
        4. Otherwise, return on_success or next in linear sequence
        5. Return None if end of workflow

        Args:
            phase: Current phase definition
            outcome: Outcome from phase execution
            artifacts: Collected artifacts from phase

        Returns:
            Next phase ID or None if workflow complete
        """

        # Track visited phases
        pipeline = self.request.metadata.get("pipeline", {})
        visited = pipeline.get("visited_phases", [])
        visited.append(phase.id)
        pipeline["visited_phases"] = visited
        self.request.metadata["pipeline"] = pipeline

        # Check for explicit transitions
        if phase.on_success or phase.on_failure:
            # Evaluate failure condition
            if phase.failure_condition:
                failed = self._evaluate_condition(
                    condition=phase.failure_condition,
                    outcome=outcome,
                    artifacts=artifacts,
                )

                if failed:
                    # Loop back
                    next_phase = phase.on_failure
                    self.stream({
                        "event": "transition",
                        "type": "loop_back",
                        "from": phase.id,
                        "to": next_phase,
                        "reason": f"Failure condition met: {phase.failure_condition.check}",
                    })
                    logger.info(
                        f"Phase {phase.id} failed condition, looping to {next_phase}",
                        extra={
                            "phase_id": phase.id,
                            "next_phase": next_phase,
                            "condition": phase.failure_condition.check,
                        }
                    )
                    return next_phase

            # Success path
            next_phase = phase.on_success
            self.stream({
                "event": "transition",
                "type": "success",
                "from": phase.id,
                "to": next_phase,
                "reason": "Phase completed successfully",
            })
            logger.info(
                f"Phase {phase.id} succeeded, moving to {next_phase}",
                extra={"phase_id": phase.id, "next_phase": next_phase}
            )
            return next_phase

        # Linear flow (default)
        current_index = self.workflow.steps.index(phase)
        if current_index < len(self.workflow.steps) - 1:
            next_phase = self.workflow.steps[current_index + 1]
            self.stream({
                "event": "transition",
                "type": "linear",
                "from": phase.id,
                "to": next_phase.id,
                "reason": "Linear progression",
            })
            return next_phase.id

        # End of workflow
        self.stream({
            "event": "transition",
            "type": "complete",
            "from": phase.id,
            "to": None,
            "reason": "Workflow complete",
        })
        logger.info(f"Workflow complete at phase {phase.id}")
        return None

    def _evaluate_condition(
        self,
        condition: FailureCondition,
        outcome: AgentOutcome,
        artifacts: Dict[str, Any],
    ) -> bool:
        """
        Evaluate failure condition from DSL.

        Supports various check types:
        - test_exit_code: Check test command exit code
        - vulnerabilities_count: Parse SAST report
        - review_approved: Parse review checklist
        - discovery_recommendation: Parse discovery decision
        - ci_status: Parse CI report

        Args:
            condition: FailureCondition from DSL
            outcome: AgentOutcome from phase
            artifacts: Collected artifacts

        Returns:
            True if condition is met (failure), False otherwise
        """

        actual_value = None

        # Get actual value based on check type
        if condition.check == "test_exit_code":
            # Check test command exit code from artifacts or outcome
            actual_value = artifacts.get("test_exit_code", outcome.exit_code)

        elif condition.check == "vulnerabilities_count":
            # Parse SAST report
            sast_artifact = artifacts.get("sast_report.json")
            if sast_artifact:
                try:
                    import json
                    sast_data = json.loads(sast_artifact["content"])
                    actual_value = len(sast_data.get("vulnerabilities", []))
                except Exception:
                    actual_value = 0
            else:
                actual_value = 0

        elif condition.check == "review_approved":
            # Parse review checklist
            checklist_artifact = artifacts.get("checklist.yaml")
            if checklist_artifact:
                try:
                    import yaml
                    checklist_data = yaml.safe_load(checklist_artifact["content"])
                    actual_value = checklist_data.get("approved", True)
                except Exception:
                    actual_value = True
            else:
                actual_value = True

        elif condition.check == "discovery_recommendation":
            # Parse discovery decision
            decision_artifact = artifacts.get("discovery_decision.yaml")
            if decision_artifact:
                try:
                    import yaml
                    decision_data = yaml.safe_load(decision_artifact["content"])
                    actual_value = decision_data.get("recommendation", "proceed")
                except Exception:
                    actual_value = "proceed"
            else:
                actual_value = "proceed"

        elif condition.check == "ci_status":
            # Parse CI report
            ci_artifact = artifacts.get("ci_report.json")
            if ci_artifact:
                try:
                    import json
                    ci_data = json.loads(ci_artifact["content"])
                    actual_value = ci_data.get("status", "passed")
                except Exception:
                    actual_value = "passed"
            else:
                actual_value = "passed"

        else:
            logger.warning(f"Unknown condition check type: {condition.check}")
            return False

        # Evaluate operator
        result = False
        if condition.operator == "==":
            result = actual_value == condition.value
        elif condition.operator == "!=":
            result = actual_value != condition.value
        elif condition.operator == ">":
            result = actual_value > condition.value
        elif condition.operator == "<":
            result = actual_value < condition.value
        elif condition.operator == "in":
            result = actual_value in condition.value

        logger.debug(
            f"Condition evaluation: {condition.check} {condition.operator} {condition.value} => "
            f"{actual_value} => {result}",
            extra={
                "check": condition.check,
                "operator": condition.operator,
                "expected": condition.value,
                "actual": actual_value,
                "result": result,
            }
        )

        return result
