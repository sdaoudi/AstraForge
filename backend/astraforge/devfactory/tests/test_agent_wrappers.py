"""Tests for agent wrappers (Codex, Claude Code, Gemini, Aider)"""

import sys
import pytest
from unittest.mock import Mock, MagicMock, patch
from dataclasses import dataclass

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner, CommandResult
from astraforge.devfactory.agents.codex import CodexAgentWrapper
from astraforge.devfactory.agents.claude_code import ClaudeCodeAgentWrapper
from astraforge.devfactory.agents.gemini import GeminiAgentWrapper
from astraforge.devfactory.agents.aider import AiderAgentWrapper
from astraforge.devfactory.agents.base import AgentOutcome


@pytest.fixture
def mock_runner():
    """Mock CommandRunner"""
    runner = Mock(spec=CommandRunner)
    return runner


@pytest.fixture
def workspace_context():
    """Mock WorkspaceContext"""
    return WorkspaceContext(
        ref="test-workspace",
        mode="docker",
        repository="test/repo",
        branch="main",
        path="/workspace",
        metadata={"container": "test-container"},
    )


@pytest.fixture
def stream_callback():
    """Mock stream callback"""
    return Mock()


class TestCodexAgentWrapper:
    """Tests for CodexAgentWrapper"""

    def test_initialization(self, mock_runner):
        """Test wrapper initialization"""
        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        assert wrapper.runner == mock_runner
        assert wrapper.proxy_url == "http://proxy:8080"

    @patch('astraforge.devfactory.agents.codex.CodexWorkspaceOperator')
    def test_run_success(self, mock_operator_class, mock_runner, workspace_context, stream_callback):
        """Test successful codex execution"""
        # Mock CodexWorkspaceOperator instance
        mock_operator = Mock()
        mock_operator._codex_command.return_value = ["codex", "exec", "--model", "gpt-4", "test"]
        mock_operator._read_history_file.return_value = "conversation history"
        mock_operator._read_final_message.return_value = "Task completed"
        mock_operator._history_last_assistant.return_value = "Task completed"
        mock_operator_class.return_value = mock_operator

        # Mock command execution
        mock_runner.run.return_value = CommandResult(
            exit_code=0,
            stdout="Success",
            stderr="",
        )

        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        outcome = wrapper.run(
            workspace=workspace_context,
            prompt="Write a function to add two numbers",
            artifacts={},
            model="gpt-4",
            provider="openai",
            stream=stream_callback,
        )

        assert outcome.status == "completed"
        assert outcome.exit_code == 0
        assert stream_callback.called

    def test_run_failure(self, mock_runner, workspace_context, stream_callback):
        """Test failed codex execution"""
        # Mock command results
        mock_runner.run.side_effect = Exception("Command failed")

        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        outcome = wrapper.run(
            workspace=workspace_context,
            prompt="Write a function",
            artifacts={},
            model="gpt-4",
            provider="openai",
            stream=stream_callback,
        )

        assert outcome.status == "failed"
        assert outcome.exit_code == 1
        assert "Command failed" in outcome.failure_reason

    def test_wrap_exec_docker(self, mock_runner):
        """Test command wrapping for Docker"""
        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        command = wrapper._wrap_exec("container-id", "docker", ["ls", "-la"])
        assert command == ["docker", "exec", "container-id", "ls", "-la"]

    def test_wrap_exec_docker_with_cwd(self, mock_runner):
        """Test command wrapping for Docker with working directory"""
        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        command = wrapper._wrap_exec("container-id", "docker", ["ls", "-la"], cwd="/workspace")
        assert command == ["docker", "exec", "-w", "/workspace", "container-id", "ls", "-la"]

    @patch.dict("os.environ", {"K8S_NAMESPACE": "test-ns"})
    def test_wrap_exec_k8s(self, mock_runner):
        """Test command wrapping for Kubernetes"""
        wrapper = CodexAgentWrapper(mock_runner, "http://proxy:8080")
        command = wrapper._wrap_exec("pod-id", "k8s", ["ls", "-la"])
        assert command == ["kubectl", "exec", "-n", "test-ns", "pod-id", "--", "ls", "-la"]


class TestClaudeCodeAgentWrapper:
    """Tests for ClaudeCodeAgentWrapper"""

    def test_initialization(self, mock_runner):
        """Test wrapper initialization"""
        wrapper = ClaudeCodeAgentWrapper(mock_runner)
        assert wrapper.runner == mock_runner

    def test_run_placeholder(self, mock_runner, workspace_context, stream_callback):
        """Test placeholder returns not implemented status"""
        wrapper = ClaudeCodeAgentWrapper(mock_runner)
        outcome = wrapper.run(
            workspace=workspace_context,
            prompt="Refactor this function",
            artifacts={},
            model="claude-sonnet-4.5",
            provider="anthropic",
            stream=stream_callback,
        )

        assert outcome.status == "failed"
        assert outcome.exit_code == 1
        assert "not implemented" in outcome.failure_reason.lower()
        assert outcome.metrics["implementation_status"] == "placeholder"
        assert stream_callback.called


class TestGeminiAgentWrapper:
    """Tests for GeminiAgentWrapper"""

    def test_initialization(self, mock_runner):
        """Test wrapper initialization"""
        wrapper = GeminiAgentWrapper(mock_runner, "http://proxy:8080")
        assert wrapper.runner == mock_runner
        assert wrapper.proxy_url == "http://proxy:8080"

    def test_run_missing_package(self, mock_runner, workspace_context, stream_callback):
        """Test execution fails without google-generativeai package"""
        with patch.dict("sys.modules", {"google.generativeai": None}):
            wrapper = GeminiAgentWrapper(mock_runner, "http://proxy:8080")
            outcome = wrapper.run(
                workspace=workspace_context,
                prompt="Generate code",
                artifacts={},
                model="gemini-pro",
                provider="google",
                stream=stream_callback,
            )

            assert outcome.status == "failed"
            assert "not installed" in outcome.failure_reason.lower()
            assert stream_callback.called

    def test_run_missing_api_key(self, mock_runner, workspace_context, stream_callback):
        """Test execution fails without API key"""
        # Mock google.generativeai as importable but no API key
        mock_genai = Mock()
        with patch.dict("sys.modules", {"google.generativeai": mock_genai}):
            with patch.dict("os.environ", {}, clear=True):
                wrapper = GeminiAgentWrapper(mock_runner, "http://proxy:8080")
                outcome = wrapper.run(
                    workspace=workspace_context,
                    prompt="Generate code",
                    artifacts={},
                    model="gemini-pro",
                    provider="google",
                    stream=stream_callback,
                )

                assert outcome.status == "failed"
                assert "API key not found" in outcome.failure_reason
                assert stream_callback.called

    def test_run_success(self, mock_runner, workspace_context, stream_callback):
        """Test successful Gemini execution"""
        # Mock google.generativeai module
        mock_genai = Mock()
        mock_response = Mock()
        mock_response.text = "Generated response from Gemini"
        mock_response.usage_metadata = Mock()
        mock_response.usage_metadata.prompt_token_count = 100
        mock_response.usage_metadata.candidates_token_count = 50
        mock_response.usage_metadata.total_token_count = 150

        mock_chat = Mock()
        mock_chat.send_message.return_value = mock_response

        mock_model = Mock()
        mock_model.start_chat.return_value = mock_chat

        mock_model_class = Mock(return_value=mock_model)
        mock_genai.GenerativeModel = mock_model_class
        mock_genai.configure = Mock()

        with patch.dict("sys.modules", {"google.generativeai": mock_genai}):
            with patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"}):
                wrapper = GeminiAgentWrapper(mock_runner, "http://proxy:8080")
                outcome = wrapper.run(
                    workspace=workspace_context,
                    prompt="Generate code",
                    artifacts={},
                    model="gemini-2.0-flash-exp",
                    provider="google",
                    stream=stream_callback,
                )

                assert outcome.status == "completed"
                assert outcome.exit_code == 0
                assert outcome.final_message == "Generated response from Gemini"
                assert outcome.metrics["model"] == "gemini-2.0-flash-exp"
                assert outcome.metrics["prompt_tokens"] == 100
                assert outcome.metrics["completion_tokens"] == 50
                assert stream_callback.called

    def test_build_context_empty_artifacts(self, mock_runner):
        """Test context building with empty artifacts"""
        wrapper = GeminiAgentWrapper(mock_runner)
        context = wrapper._build_context({})
        assert context == ""

    def test_build_context_with_artifacts(self, mock_runner):
        """Test context building with artifacts"""
        wrapper = GeminiAgentWrapper(mock_runner)
        artifacts = {
            "prd.md": {"content": "Product requirements document"},
            "spec.md": {"content": "Technical specification"},
            "_diff": {"content": "+ code changes"},  # Should be skipped
        }
        context = wrapper._build_context(artifacts)

        assert "prd.md" in context
        assert "spec.md" in context
        assert "_diff" not in context
        assert "Product requirements document" in context

    def test_format_history(self, mock_runner):
        """Test conversation history formatting"""
        wrapper = GeminiAgentWrapper(mock_runner)
        history = [
            {"role": "user", "content": "Hello"},
            {"role": "model", "content": "Hi there!"},
        ]
        formatted = wrapper._format_history(history)

        assert "[USER]" in formatted
        assert "[MODEL]" in formatted
        assert "Hello" in formatted
        assert "Hi there!" in formatted


class TestAiderAgentWrapper:
    """Tests for AiderAgentWrapper"""

    def test_initialization(self, mock_runner):
        """Test wrapper initialization"""
        wrapper = AiderAgentWrapper(mock_runner)
        assert wrapper.runner == mock_runner

    def test_get_api_key_openai(self, mock_runner):
        """Test API key retrieval for OpenAI"""
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-openai-key"}):
            wrapper = AiderAgentWrapper(mock_runner)
            key = wrapper._get_api_key("openai")
            assert key == "test-openai-key"

    def test_get_api_key_anthropic(self, mock_runner):
        """Test API key retrieval for Anthropic"""
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-anthropic-key"}):
            wrapper = AiderAgentWrapper(mock_runner)
            key = wrapper._get_api_key("anthropic")
            assert key == "test-anthropic-key"

    def test_get_api_key_google(self, mock_runner):
        """Test API key retrieval for Google"""
        with patch.dict("os.environ", {"GOOGLE_API_KEY": "test-google-key"}):
            wrapper = AiderAgentWrapper(mock_runner)
            key = wrapper._get_api_key("google")
            assert key == "test-google-key"

    def test_get_env_var_name(self, mock_runner):
        """Test environment variable name generation"""
        wrapper = AiderAgentWrapper(mock_runner)
        assert wrapper._get_env_var_name("openai") == "OPENAI_API_KEY"
        assert wrapper._get_env_var_name("anthropic") == "ANTHROPIC_API_KEY"
        assert wrapper._get_env_var_name("google") == "GOOGLE_API_KEY"
        assert wrapper._get_env_var_name("custom") == "CUSTOM_API_KEY"

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    def test_run_success(self, mock_runner, workspace_context, stream_callback):
        """Test successful aider execution"""
        # Mock command results
        mock_runner.run.return_value = CommandResult(
            exit_code=0,
            stdout="Aider made changes successfully\nTokens: 1000",
            stderr="",
        )

        wrapper = AiderAgentWrapper(mock_runner)
        outcome = wrapper.run(
            workspace=workspace_context,
            prompt="Fix the bug",
            artifacts={},
            model="gpt-4",
            provider="openai",
            stream=stream_callback,
        )

        assert outcome.status == "completed"
        assert outcome.exit_code == 0
        assert outcome.metrics["model"] == "gpt-4"
        assert outcome.metrics["provider"] == "openai"

    def test_run_missing_api_key(self, mock_runner, workspace_context, stream_callback):
        """Test execution fails without API key"""
        with patch.dict("os.environ", {}, clear=True):
            wrapper = AiderAgentWrapper(mock_runner)
            outcome = wrapper.run(
                workspace=workspace_context,
                prompt="Test",
                artifacts={},
                model="gpt-4",
                provider="openai",
                stream=stream_callback,
            )

            assert outcome.status == "failed"
            assert "API key not found" in outcome.failure_reason

    def test_extract_final_message(self, mock_runner):
        """Test extracting final message from aider output"""
        wrapper = AiderAgentWrapper(mock_runner)

        # Test with tokens marker - summary comes BEFORE tokens (actual aider format)
        stdout = """Line 1
Line 2
Summary line 1
Summary line 2
Tokens: 1000"""
        final = wrapper._extract_final_message(stdout)
        assert "Summary line 1" in final
        assert "Summary line 2" in final

        # Test fallback (no tokens marker)
        stdout = """Line 1
Line 2
Line 3
Line 4
Line 5
Line 6"""
        final = wrapper._extract_final_message(stdout)
        # Should get last 5 lines
        assert "Line 2" in final or "Line 3" in final

        # Empty stdout
        final = wrapper._extract_final_message("")
        assert final == ""

    def test_wrap_exec_with_env_docker(self, mock_runner):
        """Test command wrapping with environment variables for Docker"""
        wrapper = AiderAgentWrapper(mock_runner)
        command = wrapper._wrap_exec_with_env(
            "container-id",
            "docker",
            ["aider", "--help"],
            env_vars={"OPENAI_API_KEY": "test-key"},
        )
        assert "docker" in command
        assert "exec" in command
        assert "-e" in command
        assert "OPENAI_API_KEY=test-key" in command
        assert "container-id" in command
        assert "aider" in command

    @patch.dict("os.environ", {"K8S_NAMESPACE": "test-ns"})
    def test_wrap_exec_with_env_k8s(self, mock_runner):
        """Test command wrapping with environment variables for Kubernetes"""
        wrapper = AiderAgentWrapper(mock_runner)
        command = wrapper._wrap_exec_with_env(
            "pod-id",
            "k8s",
            ["aider", "--help"],
            env_vars={"ANTHROPIC_API_KEY": "test-key"},
        )
        assert "kubectl" in command
        assert "exec" in command
        assert "--env" in command
        assert "ANTHROPIC_API_KEY=test-key" in command
        assert "pod-id" in command


class TestAgentOutcome:
    """Tests for AgentOutcome dataclass"""

    def test_as_dict(self):
        """Test conversion to dictionary"""
        outcome = AgentOutcome(
            status="completed",
            exit_code=0,
            history="conversation history",
            final_message="Done!",
            diff="+ new line",
            metrics={"tokens": 1000},
        )

        result = outcome.as_dict()
        assert result["status"] == "completed"
        assert result["exit_code"] == 0
        assert result["history"] == "conversation history"
        assert result["final_message"] == "Done!"
        assert result["diff"] == "+ new line"
        assert result["metrics"] == {"tokens": 1000}

    def test_as_dict_with_failure(self):
        """Test conversion with failure reason"""
        outcome = AgentOutcome(
            status="failed",
            exit_code=1,
            history="",
            final_message="",
            failure_reason="API key missing",
        )

        result = outcome.as_dict()
        assert result["status"] == "failed"
        assert result["failure_reason"] == "API key missing"
