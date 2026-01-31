"""Data structures for workflow DSL"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


@dataclass
class ApprovalPolicy:
    """Configuration for approval gate behavior"""

    timeout_minutes: int = 60
    on_timeout: str = "pause"  # pause | auto_approve | auto_reject | escalate
    escalation_to: Optional[str] = None
    escalation_after_minutes: int = 120


@dataclass
class WorkflowDefaults:
    """Default settings for workflow execution"""

    validation_mode: str = "yolo_light"  # yolo | yolo_light | validation
    retries: int = 2
    timeout_minutes: int = 45
    checkpoint_on_success: bool = True
    approval_policy: ApprovalPolicy = field(default_factory=ApprovalPolicy)
    runtime: str = "codex"
    model: str = "gpt-5.2"
    provider: str = "azure"
    reasoning_effort: str = "high"


@dataclass
class PhaseInput:
    """Input specification for a phase"""

    type: str  # "user_prompt" | "from_step" | "codebase" | "project_context"
    path: Optional[str] = None
    from_step: Optional[str] = None
    include: Optional[List[str]] = None
    optional: bool = False
    as_: Optional[str] = None  # Alias name for the input


@dataclass
class PhaseOutput:
    """Output specification for a phase"""

    path: str
    schema: Optional[str] = None
    multiple: bool = False
    template: Optional[str] = None


@dataclass
class FailureCondition:
    """Condition to evaluate phase failure"""

    check: str  # Field to check (e.g., "test_exit_code", "vulnerabilities_count")
    operator: str  # "==" | "!=" | ">" | "<" | "in"
    value: Any  # Expected value


@dataclass
class PhaseDefinition:
    """Definition of a single workflow phase"""

    id: str
    agent: str
    description: str
    runtime: str = "codex"
    model: str = "gpt-5.2"
    provider: str = "azure"
    reasoning_effort: str = "high"
    depends_on: Optional[List[str]] = None
    inputs: List[PhaseInput] = field(default_factory=list)
    outputs: List[PhaseOutput] = field(default_factory=list)
    capabilities: Optional[Dict[str, Any]] = None
    policies: Optional[Dict[str, Any]] = None
    requires_approval: Optional[bool] = None
    on_success: Optional[str] = None
    on_failure: Optional[str] = None
    failure_condition: Optional[FailureCondition] = None
    optional: bool = False
    skip_if: Optional[str] = None
    retry_count: int = 0

    @property
    def name(self) -> str:
        """Display name for the phase"""
        return self.description or self.id
