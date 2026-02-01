"""Aider CLI agent wrapper for DevFactory"""

import logging
import os
from typing import Dict, Any, Callable

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner
from .base import AgentWrapper, AgentOutcome, BaseAgentWrapper
from ..workspace_utils import wrap_exec_command

logger = logging.getLogger(__name__)


class AiderAgentWrapper(BaseAgentWrapper):
    """
    Wrapper for Aider CLI agent.

    Aider is an AI pair programming tool that works with LLMs to edit code.
    https://aider.chat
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
        Execute Aider CLI with given prompt.

        Args:
            workspace: WorkspaceContext with container reference
            prompt: Prompt text to send to agent
            artifacts: Previous phase artifacts (for context)
            model: LLM model to use (e.g., "gpt-4", "claude-3-opus-20240229")
            provider: LLM provider (e.g., "openai", "anthropic")
            stream: Callback for streaming events

        Returns:
            AgentOutcome with execution results
        """
        identifier = workspace.metadata.get("container")
        mode = workspace.mode

        # Write prompt to file
        prompt_file = f"{workspace.path}/.astraforge/current_prompt.txt"
        stream({"event": "status", "message": "Writing prompt to workspace..."})

        try:
            self._write_file(identifier, mode, prompt_file, prompt)

            # Get API key based on provider
            api_key = self._get_api_key(provider)
            if not api_key:
                raise ValueError(f"API key not found for provider: {provider}")

            # Build aider command
            # Aider uses --message for prompts, --yes for auto-accept, --no-auto-commits to control commits
            command = [
                "aider",
                "--model",
                model,
                "--message-file",
                prompt_file,
                "--yes",  # Auto-accept suggestions
                "--no-auto-commits",  # We'll handle commits via DevFactory
                "--chat-history-file",
                f"{workspace.path}/.astraforge/aider_history.txt",
            ]

            # Set API key environment variable
            env_var_name = self._get_env_var_name(provider)
            env_vars = {env_var_name: api_key}

            stream({
                "event": "status",
                "message": f"Executing Aider with {model} ({provider})..."
            })

            # Execute aider
            result = self._exec_in_workspace(identifier, mode, command, stream, env_vars)

            # Collect results
            history_file = f"{workspace.path}/.astraforge/aider_history.txt"
            history = self._read_file(identifier, mode, history_file)

            # Aider prints to stdout, extract final message
            final_message = self._extract_final_message(result.stdout)

            # Get diff if available
            diff = self._get_diff(identifier, mode, workspace.path)

            return AgentOutcome(
                status="completed" if result.exit_code == 0 else "failed",
                exit_code=result.exit_code,
                history=history,
                final_message=final_message,
                diff=diff,
                metrics={
                    "exit_code": result.exit_code,
                    "stdout_length": len(result.stdout),
                    "model": model,
                    "provider": provider,
                },
            )

        except Exception as exc:
            logger.error(f"Aider execution failed: {exc}")
            return AgentOutcome(
                status="failed",
                exit_code=1,
                history="",
                final_message="",
                failure_reason=str(exc),
            )

    def _get_api_key(self, provider: str) -> str:
        """Get API key for provider"""
        if provider == "openai":
            return os.getenv("OPENAI_API_KEY", "")
        elif provider == "anthropic":
            return os.getenv("ANTHROPIC_API_KEY", "")
        elif provider == "google":
            return os.getenv("GOOGLE_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
        else:
            # Try generic pattern
            return os.getenv(f"{provider.upper()}_API_KEY", "")

    def _get_env_var_name(self, provider: str) -> str:
        """Get environment variable name for provider"""
        if provider == "openai":
            return "OPENAI_API_KEY"
        elif provider == "anthropic":
            return "ANTHROPIC_API_KEY"
        elif provider == "google":
            return "GOOGLE_API_KEY"
        else:
            return f"{provider.upper()}_API_KEY"

    def _extract_final_message(self, stdout: str) -> str:
        """Extract final message from aider output"""
        if not stdout:
            return ""

        # Aider prints summaries before the token count at the end
        lines = stdout.strip().split("\n")

        # Look for "Tokens:" line, extract lines before it as summary
        tokens_index = -1
        for i, line in enumerate(lines):
            if "Tokens:" in line:
                tokens_index = i
                break

        if tokens_index > 0:
            # Get lines before "Tokens:" (skip empty lines at the end)
            summary_lines = []
            for i in range(tokens_index - 1, -1, -1):
                if lines[i].strip():
                    summary_lines.insert(0, lines[i])
                elif summary_lines:
                    # Stop at first empty line after we've collected some content
                    break

            if summary_lines:
                return "\n".join(summary_lines)

        # Fallback: get last non-empty lines
        non_empty = [line for line in lines if line.strip()]
        return "\n".join(non_empty[-5:]) if len(non_empty) >= 5 else "\n".join(non_empty)

    def _exec_in_workspace(
        self, identifier: str, mode: str, command: list, stream: Callable, env_vars: Dict[str, str] = None
    ):
        """Execute command in workspace with streaming and environment variables (override with env vars support)"""
        wrapped_command = self._wrap_exec_with_env(identifier, mode, command, env_vars)
        return self.runner.run(wrapped_command, stream=stream)

    def _wrap_exec_with_env(
        self, identifier: str, mode: str, command: list, env_vars: Dict[str, str] = None, cwd: str = None
    ):
        """Wrap command for execution with environment variables"""
        return wrap_exec_command(identifier, mode, command, cwd=cwd, env_vars=env_vars)
