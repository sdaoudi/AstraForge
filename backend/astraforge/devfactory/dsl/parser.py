"""YAML workflow parser"""

import yaml
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

from .schemas import (
    ApprovalPolicy,
    WorkflowDefaults,
    PhaseInput,
    PhaseOutput,
    FailureCondition,
    PhaseDefinition,
)


@dataclass
class WorkflowDefinition:
    """Complete workflow definition"""

    version: str
    name: str
    description: str
    defaults: WorkflowDefaults
    steps: List[PhaseDefinition]

    def get_phase(self, phase_id: str) -> Optional[PhaseDefinition]:
        """Get phase by ID"""
        for phase in self.steps:
            if phase.id == phase_id:
                return phase
        return None

    def get_phase_index(self, phase_id: str) -> Optional[int]:
        """Get index of phase in steps list"""
        for i, phase in enumerate(self.steps):
            if phase.id == phase_id:
                return i
        return None


class WorkflowParser:
    """Parser for YAML workflow definitions"""

    def parse(self, yaml_content: str) -> WorkflowDefinition:
        """
        Parse YAML to WorkflowDefinition.

        Args:
            yaml_content: YAML string content

        Returns:
            WorkflowDefinition object

        Raises:
            yaml.YAMLError: If YAML is invalid
            ValueError: If required fields are missing
        """
        data = yaml.safe_load(yaml_content)

        # Validate required fields
        if "name" not in data:
            raise ValueError("Workflow must have a 'name' field")

        # Parse defaults
        defaults = self._parse_defaults(data.get("defaults", {}))

        # Parse steps
        steps = self._parse_steps(data.get("steps", []), defaults)

        return WorkflowDefinition(
            version=data.get("version", "0.1"),
            name=data["name"],
            description=data.get("description", ""),
            defaults=defaults,
            steps=steps,
        )

    def _parse_defaults(self, defaults_data: Dict[str, Any]) -> WorkflowDefaults:
        """Parse workflow defaults section"""

        # Parse approval policy
        approval_policy_data = defaults_data.get("approval_policy", {})
        approval_policy = ApprovalPolicy(
            timeout_minutes=approval_policy_data.get("timeout_minutes", 60),
            on_timeout=approval_policy_data.get("on_timeout", "pause"),
            escalation_to=approval_policy_data.get("escalation_to"),
            escalation_after_minutes=approval_policy_data.get(
                "escalation_after_minutes", 120
            ),
        )

        return WorkflowDefaults(
            validation_mode=defaults_data.get("validation_mode", "yolo_light"),
            retries=defaults_data.get("retries", 2),
            timeout_minutes=defaults_data.get("timeout_minutes", 45),
            checkpoint_on_success=defaults_data.get("checkpoint_on_success", True),
            approval_policy=approval_policy,
            runtime=defaults_data.get("runtime", "codex"),
            model=defaults_data.get("model", "gpt-5.2"),
            provider=defaults_data.get("provider", "azure"),
            reasoning_effort=defaults_data.get("reasoning_effort", "high"),
        )

    def _parse_steps(
        self, steps_data: List[Dict[str, Any]], defaults: WorkflowDefaults
    ) -> List[PhaseDefinition]:
        """Parse workflow steps section"""

        steps = []
        for step_data in steps_data:
            # Validate required fields
            if "id" not in step_data:
                raise ValueError("Step must have an 'id' field")
            if "agent" not in step_data:
                raise ValueError(f"Step '{step_data['id']}' must have an 'agent' field")

            # Parse inputs
            inputs = []
            for input_data in step_data.get("inputs", []):
                inputs.append(
                    PhaseInput(
                        type=input_data.get("type"),
                        path=input_data.get("path"),
                        from_step=input_data.get("from_step"),
                        include=input_data.get("include"),
                        optional=input_data.get("optional", False),
                        as_=input_data.get("as"),
                    )
                )

            # Parse outputs
            outputs = []
            for output_data in step_data.get("outputs", []):
                outputs.append(
                    PhaseOutput(
                        path=output_data.get("path"),
                        schema=output_data.get("schema"),
                        multiple=output_data.get("multiple", False),
                        template=output_data.get("template"),
                    )
                )

            # Parse failure condition
            failure_condition = None
            if "failure_condition" in step_data:
                fc_data = step_data["failure_condition"]
                failure_condition = FailureCondition(
                    check=fc_data.get("check"),
                    operator=fc_data.get("operator"),
                    value=fc_data.get("value"),
                )

            step = PhaseDefinition(
                id=step_data["id"],
                agent=step_data["agent"],
                description=step_data.get("description", ""),
                runtime=step_data.get("runtime", defaults.runtime),
                model=step_data.get("model", defaults.model),
                provider=step_data.get("provider", defaults.provider),
                reasoning_effort=step_data.get("reasoning_effort", defaults.reasoning_effort),
                depends_on=step_data.get("depends_on"),
                inputs=inputs,
                outputs=outputs,
                capabilities=step_data.get("capabilities"),
                policies=step_data.get("policies"),
                requires_approval=step_data.get("requires_approval"),
                on_success=step_data.get("on_success"),
                on_failure=step_data.get("on_failure"),
                failure_condition=failure_condition,
                optional=step_data.get("optional", False),
                skip_if=step_data.get("skip_if"),
            )
            steps.append(step)

        return steps
