"""Claude Code CLI agent wrapper for DevFactory (Placeholder)"""

import logging
from typing import Dict, Any, Callable

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner
from .base import AgentWrapper, AgentOutcome, BaseAgentWrapper

logger = logging.getLogger(__name__)


class ClaudeCodeAgentWrapper(BaseAgentWrapper):
    """
    Placeholder wrapper for Claude Code CLI agent.

    TODO: Implement Claude Code integration when ClaudeCodeWorkspaceOperator is created.

    Future implementation should:
    - Create ClaudeCodeWorkspaceOperator similar to CodexWorkspaceOperator
    - Delegate to ClaudeCodeWorkspaceOperator for command building
    - Support Claude Sonnet 4.5, Opus 4.5, and other Claude models
    - Handle Claude Code CLI flags and configuration
    - Implement history and message extraction
    - Follow the same delegation pattern as CodexAgentWrapper

    For now, this returns a "not implemented" status.
    """

    def __init__(self, runner: CommandRunner):
        super().__init__(runner)

    def run(
        self,
        workspace: WorkspaceContext,
        prompt: str,
        artifacts: Dict[str, Any],
        *,
        model: str,
        provider: str,
        reasoning_effort: str = "high",
        reasoning_check: bool | None = None,
        stream: Callable,
    ) -> AgentOutcome:
        """
        Placeholder - Claude Code integration not yet implemented.

        Args:
            workspace: WorkspaceContext with container reference
            prompt: Prompt text to send to agent
            artifacts: Previous phase artifacts (for context)
            model: Claude model to use (e.g., "claude-sonnet-4.5", "claude-opus-4.5")
            provider: Should be "anthropic"
            stream: Callback for streaming events

        Returns:
            AgentOutcome with "not implemented" status
        """
        stream({
            "event": "warning",
            "message": "Claude Code agent is not yet implemented. Use Codex instead."
        })

        logger.warning(
            "Claude Code agent called but not implemented. Model: %s, Provider: %s",
            model,
            provider,
        )

        return AgentOutcome(
            status="failed",
            exit_code=1,
            history="",
            final_message="Claude Code agent integration is not yet implemented. Please use Codex agent.",
            failure_reason="Claude Code agent not implemented",
            metrics={
                "model": model,
                "provider": provider,
                "implementation_status": "placeholder",
            },
        )
