"""Codex CLI agent wrapper for DevFactory"""

import logging
from typing import Dict, Any, Callable
from dataclasses import dataclass

from astraforge.domain.models.request import Request, RequestPayload
from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner, CodexWorkspaceOperator
from .base import AgentWrapper, AgentOutcome, BaseAgentWrapper

logger = logging.getLogger(__name__)


class CodexAgentWrapper(BaseAgentWrapper):
    """
    Wrapper for Codex CLI agent.

    Executes Codex CLI in a provisioned workspace with streaming support.
    Delegates to CodexWorkspaceOperator for actual execution logic.
    """

    def __init__(self, runner: CommandRunner, proxy_url: str):
        super().__init__(runner)
        self.proxy_url = proxy_url
        # Create a CodexWorkspaceOperator instance to delegate command building and execution
        # We use a mock provisioner since prepare/teardown are already handled by MultiAgentWorkspaceOperator
        from astraforge.infrastructure.provisioners.docker import DockerProvisioner
        self.codex_operator = CodexWorkspaceOperator(
            provisioner=DockerProvisioner(),
            runner=runner,
        )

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
        Execute Codex CLI with given prompt.

        Delegates to CodexWorkspaceOperator's _codex_command() to build the command
        and uses its history/final_message extraction logic.

        Args:
            workspace: WorkspaceContext with container reference
            prompt: Prompt text to send to agent
            artifacts: Previous phase artifacts (for context)
            model: LLM model to use (e.g., "gpt-5.2")
            provider: LLM provider (e.g., "azure")
            reasoning_effort: Reasoning effort level (e.g., "high", "medium", "low")
            stream: Callback for streaming events

        Returns:
            AgentOutcome with execution results
        """
        try:
            # Create a mock Request object with the prompt and LLM config
            # This allows us to use CodexWorkspaceOperator's _codex_command() method
            llm_config: Dict[str, Any] = {
                "provider": provider,
                "model": model,
                "reasoning_effort": reasoning_effort,
            }
            if reasoning_check is not None:
                llm_config["reasoning_check"] = reasoning_check
            request = Request(
                id="devfactory-phase",
                user_id="devfactory",
                tenant_id="",
                source="devfactory",
                sender="",
                payload=RequestPayload(
                    title=prompt,
                    description=prompt,
                    context={},
                ),
                metadata={
                    "llm": llm_config
                }
            )

            # Update workspace to include proxy_url if not already set
            if not workspace.proxy_url and self.proxy_url:
                workspace = WorkspaceContext(
                    ref=workspace.ref,
                    mode=workspace.mode,
                    repository=workspace.repository,
                    branch=workspace.branch,
                    path=workspace.path,
                    proxy_url=self.proxy_url,
                    metadata=workspace.metadata,
                )

            # Use CodexWorkspaceOperator's _codex_command to build the command
            # This includes all the logic for environment variables, image handling, etc.
            command = self.codex_operator._codex_command(request, workspace)

            stream({
                "event": "status",
                "message": f"Executing Codex with {model} ({provider})..."
            })

            # Execute the command using the runner
            result = self.runner.run(command, stream=stream, allow_failure=True)

            # Use CodexWorkspaceOperator's methods to read history and final message
            history = self.codex_operator._read_history_file(workspace, stream)
            final_message = self.codex_operator._read_final_message(workspace, stream)

            # If no final_message, try to extract from history using CodexWorkspaceOperator's logic
            if not final_message and history:
                final_message = self.codex_operator._history_last_assistant(history)

            # Get diff using base class method
            identifier = workspace.metadata.get("container")
            diff = self._get_diff(identifier, workspace.mode, workspace.path)

            return AgentOutcome(
                status="completed" if result.exit_code == 0 else "failed",
                exit_code=result.exit_code,
                history=history or "",
                final_message=final_message or "",
                diff=diff,
                metrics={
                    "exit_code": result.exit_code,
                    "stdout_length": len(result.stdout),
                },
            )

        except Exception as exc:
            logger.error(f"Codex execution failed: {exc}")
            return AgentOutcome(
                status="failed",
                exit_code=1,
                history="",
                final_message="",
                failure_reason=str(exc),
            )
