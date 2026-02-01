"""Base protocol and data structures for agent wrappers"""

from dataclasses import dataclass, field
from typing import Protocol, Dict, Any, Callable, Optional

from ..workspace_utils import wrap_exec_command


@dataclass
class AgentOutcome:
    """Result of agent execution"""

    status: str  # "completed" | "failed" | "rejected"
    exit_code: int
    history: str  # Conversation history
    final_message: str
    diff: Optional[str] = None
    reports: Dict[str, Any] = field(default_factory=dict)
    failure_reason: Optional[str] = None
    metrics: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "history": self.history,
            "final_message": self.final_message,
            "diff": self.diff,
            "reports": self.reports,
            "failure_reason": self.failure_reason,
            "metrics": self.metrics,
        }


class AgentWrapper(Protocol):
    """
    Interface for CLI agent wrappers.

    Each wrapper implements this protocol to provide a consistent
    interface for executing different CLI agents (Codex, Claude Code, etc.)
    """

    def run(
        self,
        workspace,  # WorkspaceContext
        prompt: str,
        artifacts: Dict[str, Any],
        *,
        model: str,
        provider: str,
        reasoning_effort: str = "high",
        reasoning_check: Optional[bool] = None,
        stream: Callable,
    ) -> AgentOutcome:
        """
        Execute agent in workspace with given prompt.

        Args:
            workspace: WorkspaceContext with container/pod reference
            prompt: Prompt text to send to agent
            artifacts: Previous phase artifacts for context
            model: LLM model to use (e.g., "gpt-5.2", "claude-sonnet-4.5")
            provider: LLM provider (e.g., "azure", "anthropic")
            reasoning_effort: Reasoning effort level (e.g., "high", "medium", "low")
            reasoning_check: Optional reasoning toggle (primarily for Ollama)
            stream: Callback for streaming events

        Returns:
            AgentOutcome with execution results
        """
        ...


class BaseAgentWrapper:
    """
    Base class with shared utility methods for agent wrappers.

    Provides common functionality for:
    - File operations in workspace (read/write)
    - Command execution wrapping (Docker/K8s)
    - Git operations (diff)
    """

    def __init__(self, runner):
        """
        Initialize base wrapper.

        Args:
            runner: CommandRunner instance for executing commands
        """
        self.runner = runner

    def _write_file(self, identifier: str, mode: str, path: str, content: str):
        """Write content to file in workspace"""
        command = self._wrap_exec(identifier, mode, ["tee", path])
        self.runner.run(command, input_data=content)

    def _read_file(self, identifier: str, mode: str, path: str) -> str:
        """Read file content from workspace"""
        try:
            command = self._wrap_exec(identifier, mode, ["cat", path])
            result = self.runner.run(command, allow_failure=True)
            return result.stdout
        except Exception:
            return ""

    def _get_diff(self, identifier: str, mode: str, workspace_path: str) -> str:
        """Get git diff from workspace"""
        try:
            command = self._wrap_exec(
                identifier,
                mode,
                ["git", "diff", "HEAD"],
                cwd=workspace_path,
            )
            result = self.runner.run(command, allow_failure=True)
            return result.stdout
        except Exception:
            return ""

    def _exec_in_workspace(self, identifier: str, mode: str, command: list, stream: Callable):
        """Execute command in workspace with streaming"""
        wrapped_command = self._wrap_exec(identifier, mode, command)
        return self.runner.run(wrapped_command, stream=stream)

    def _wrap_exec(self, identifier: str, mode: str, command: list, cwd: str = None):
        """Wrap command for execution in Docker or Kubernetes"""
        return wrap_exec_command(identifier, mode, command, cwd=cwd)
