"""Google Gemini agent wrapper for DevFactory"""

import logging
import os
import time
from typing import Dict, Any, Callable

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner
from .base import AgentWrapper, AgentOutcome, BaseAgentWrapper

logger = logging.getLogger(__name__)


class GeminiAgentWrapper(BaseAgentWrapper):
    """
    Wrapper for Google Gemini API agent.

    Uses google-generativeai Python SDK to interact with Gemini models.
    Supports Gemini Pro, Flash, and Ultra models with streaming responses.
    """

    def __init__(self, runner: CommandRunner, proxy_url: str = None):
        super().__init__(runner)
        self.proxy_url = proxy_url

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
        Execute Gemini API with given prompt.

        Args:
            workspace: WorkspaceContext with container reference
            prompt: Prompt text to send to agent
            artifacts: Previous phase artifacts (for context)
            model: Gemini model to use (e.g., "gemini-2.0-flash-exp", "gemini-pro")
            provider: Should be "google"
            stream: Callback for streaming events

        Returns:
            AgentOutcome with execution results
        """
        try:
            # Import google-generativeai SDK
            try:
                import google.generativeai as genai
            except ImportError:
                stream({
                    "event": "error",
                    "message": "google-generativeai package not installed. Install with: pip install google-generativeai"
                })
                return AgentOutcome(
                    status="failed",
                    exit_code=1,
                    history="",
                    final_message="",
                    failure_reason="google-generativeai package not installed",
                )

            # Get API key
            api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            if not api_key:
                stream({
                    "event": "error",
                    "message": "GOOGLE_API_KEY or GEMINI_API_KEY environment variable not set"
                })
                return AgentOutcome(
                    status="failed",
                    exit_code=1,
                    history="",
                    final_message="",
                    failure_reason="API key not found for Google",
                )

            # Configure API
            genai.configure(api_key=api_key)

            stream({
                "event": "status",
                "message": f"Executing Gemini with {model}..."
            })

            # Build context from previous artifacts
            context = self._build_context(artifacts)
            full_prompt = f"{context}\n\n{prompt}" if context else prompt

            # Create generation config
            generation_config = {
                "temperature": 0.7,
                "top_p": 0.95,
                "top_k": 40,
                "max_output_tokens": 8192,
            }

            # Initialize model
            gemini_model = genai.GenerativeModel(
                model_name=model,
                generation_config=generation_config,
            )

            # Start chat session
            chat = gemini_model.start_chat(history=[])

            # Track conversation history
            conversation_history = []
            start_time = time.time()

            # Send message and stream response
            response_text = ""
            stream({"event": "agent_thinking", "message": "Gemini is processing your request..."})

            try:
                response = chat.send_message(full_prompt, stream=True)

                for chunk in response:
                    if chunk.text:
                        response_text += chunk.text
                        stream({
                            "event": "agent_chunk",
                            "chunk": chunk.text,
                        })

            except Exception as stream_error:
                logger.warning(f"Streaming error, falling back to non-streaming: {stream_error}")
                # Fallback to non-streaming
                response = chat.send_message(full_prompt, stream=False)
                response_text = response.text
                stream({
                    "event": "agent_response",
                    "message": response_text,
                })

            duration = int(time.time() - start_time)

            # Build conversation history
            conversation_history.append({
                "role": "user",
                "content": full_prompt,
            })
            conversation_history.append({
                "role": "model",
                "content": response_text,
            })

            # Extract metrics from response
            metrics = {
                "model": model,
                "provider": provider,
                "duration_seconds": duration,
            }

            # Try to get usage metadata if available
            try:
                if hasattr(response, "usage_metadata"):
                    usage = response.usage_metadata
                    metrics["prompt_tokens"] = usage.prompt_token_count
                    metrics["completion_tokens"] = usage.candidates_token_count
                    metrics["total_tokens"] = usage.total_token_count
            except Exception:
                pass

            # Save response to workspace
            identifier = workspace.metadata.get("container")
            mode = workspace.mode
            response_file = f"{workspace.path}/.astraforge/gemini_response.txt"
            self._write_file(identifier, mode, response_file, response_text)

            stream({
                "event": "status",
                "message": "Gemini execution completed successfully"
            })

            return AgentOutcome(
                status="completed",
                exit_code=0,
                history=self._format_history(conversation_history),
                final_message=response_text,
                diff="",  # Gemini API doesn't produce code diffs directly
                metrics=metrics,
            )

        except Exception as exc:
            logger.error(f"Gemini execution failed: {exc}", exc_info=True)
            stream({
                "event": "error",
                "message": f"Gemini execution failed: {exc}"
            })
            return AgentOutcome(
                status="failed",
                exit_code=1,
                history="",
                final_message="",
                failure_reason=str(exc),
                metrics={
                    "model": model,
                    "provider": provider,
                },
            )

    def _build_context(self, artifacts: Dict[str, Any]) -> str:
        """Build context from previous phase artifacts"""
        if not artifacts:
            return ""

        context_parts = ["# Context from Previous Phases\n"]

        for name, artifact in artifacts.items():
            if name == "_diff":
                continue  # Skip diff in context

            content = artifact.get("content", "")
            if content:
                # Truncate long artifacts
                truncated = content[:1000] + "..." if len(content) > 1000 else content
                context_parts.append(f"\n## {name}\n{truncated}\n")

        return "\n".join(context_parts) if len(context_parts) > 1 else ""

    def _format_history(self, history: list) -> str:
        """Format conversation history as text"""
        formatted = []
        for msg in history:
            role = msg["role"].upper()
            content = msg["content"]
            formatted.append(f"[{role}]\n{content}\n")
        return "\n".join(formatted)
