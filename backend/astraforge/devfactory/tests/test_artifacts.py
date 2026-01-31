"""Tests for artifact collection and PRD validation"""

import json
import pytest
from unittest.mock import Mock, patch

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner, CommandResult
from astraforge.devfactory.artifacts import ArtifactCollector
from astraforge.devfactory.dsl.schemas import PhaseDefinition, PhaseOutput
from astraforge.devfactory.agents.base import AgentOutcome


@pytest.fixture
def mock_runner():
    """Mock CommandRunner"""
    return Mock(spec=CommandRunner)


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
def prd_phase():
    """PRD phase definition"""
    return PhaseDefinition(
        id="prd",
        agent="Product Manager",
        description="Create Product Requirements Document",
        runtime="codex",
        model="gpt-4",
        provider="openai",
        outputs=[
            PhaseOutput(path=".astraforge/steps/02-prd/prd.md"),
            PhaseOutput(path=".astraforge/steps/02-prd/user_stories.json"),
        ],
    )


@pytest.fixture
def agent_outcome():
    """Mock AgentOutcome with diff"""
    return AgentOutcome(
        status="completed",
        exit_code=0,
        history="conversation history",
        final_message="PRD created successfully",
        diff="+ Added new PRD files",
    )


class TestArtifactCollector:
    """Tests for ArtifactCollector"""

    def test_initialization(self, mock_runner):
        """Test collector initialization"""
        collector = ArtifactCollector(mock_runner)
        assert collector.runner == mock_runner

    def test_phase_dir_name_from_output_path(self, mock_runner):
        """Test phase directory name extraction from output path"""
        collector = ArtifactCollector(mock_runner)

        phase = PhaseDefinition(
            id="prd",
            agent="PM",
            description="PRD",
            outputs=[
                PhaseOutput(path=".astraforge/steps/02-prd/prd.md")
            ],
        )

        dir_name = collector._phase_dir_name(phase)
        assert dir_name == "02-prd"

    def test_phase_dir_name_fallback_to_id(self, mock_runner):
        """Test phase directory name falls back to phase ID"""
        collector = ArtifactCollector(mock_runner)

        phase = PhaseDefinition(
            id="custom_phase",
            agent="Agent",
            description="Test",
            outputs=[],
        )

        dir_name = collector._phase_dir_name(phase)
        assert dir_name == "custom_phase"

    def test_collect_basic_artifacts(self, mock_runner, workspace_context, prd_phase, agent_outcome):
        """Test basic artifact collection"""
        # Mock ls command
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="prd.md\nuser_stories.json\n", stderr=""),
            CommandResult(exit_code=0, stdout="# PRD Document\nContent here", stderr=""),
            CommandResult(exit_code=0, stdout='{"stories": []}', stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check artifacts collected
        assert "prd.md" in artifacts
        assert "user_stories.json" in artifacts
        assert "_diff" in artifacts

        # Check artifact structure
        assert "path" in artifacts["prd.md"]
        assert "content" in artifacts["prd.md"]
        assert "hash" in artifacts["prd.md"]
        assert "size_bytes" in artifacts["prd.md"]

    def test_collect_with_prd_validation_valid_user_stories(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test artifact collection with valid user_stories.json validation"""
        valid_user_stories = json.dumps({
            "epic": "User Management",
            "version": "1.0",
            "stories": [
                {
                    "id": "US-001",
                    "title": "User login",
                    "as_a": "user",
                    "i_want": "to log in",
                    "so_that": "I can access my account",
                    "acceptance_criteria": [
                        {"criterion": "User can enter credentials", "priority": "must"}
                    ],
                    "priority": "high",
                }
            ],
        })

        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="user_stories.json\n", stderr=""),
            CommandResult(exit_code=0, stdout=valid_user_stories, stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check validation result
        assert "user_stories.json" in artifacts
        assert "validation" in artifacts["user_stories.json"]
        validation = artifacts["user_stories.json"]["validation"]
        assert validation["valid"] is True
        assert validation["schema"] == "user_stories"
        assert validation["story_count"] == 1
        assert validation["epic"] == "User Management"

    def test_collect_with_prd_validation_invalid_user_stories(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test artifact collection with invalid user_stories.json"""
        invalid_user_stories = json.dumps({
            "stories": []  # Empty stories list is invalid
        })

        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="user_stories.json\n", stderr=""),
            CommandResult(exit_code=0, stdout=invalid_user_stories, stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check validation result
        assert "user_stories.json" in artifacts
        assert "validation" in artifacts["user_stories.json"]
        validation = artifacts["user_stories.json"]["validation"]
        assert validation["valid"] is False
        assert validation["schema"] == "user_stories"
        assert "error" in validation

    def test_collect_with_prd_validation_valid_api_contract(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test artifact collection with valid api_contract.json"""
        valid_api_contract = json.dumps({
            "base_url": "/api/v1",
            "version": "1.0",
            "endpoints": [
                {
                    "id": "EP-001",
                    "method": "GET",
                    "path": "/users",
                    "description": "List users",
                    "status_codes": {"200": "Success"},
                }
            ],
        })

        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="api_contract.json\n", stderr=""),
            CommandResult(exit_code=0, stdout=valid_api_contract, stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check validation result
        assert "api_contract.json" in artifacts
        assert "validation" in artifacts["api_contract.json"]
        validation = artifacts["api_contract.json"]["validation"]
        assert validation["valid"] is True
        assert validation["schema"] == "api_contract"
        assert validation["endpoint_count"] == 1

    def test_collect_with_prd_validation_valid_data_models(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test artifact collection with valid data_models.json"""
        valid_data_models = json.dumps({
            "version": "1.0",
            "models": [
                {
                    "name": "User",
                    "description": "User model",
                    "fields": [
                        {"name": "id", "type": "integer", "required": True},
                        {"name": "email", "type": "string", "required": True},
                    ],
                }
            ],
        })

        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="data_models.json\n", stderr=""),
            CommandResult(exit_code=0, stdout=valid_data_models, stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check validation result
        assert "data_models.json" in artifacts
        assert "validation" in artifacts["data_models.json"]
        validation = artifacts["data_models.json"]["validation"]
        assert validation["valid"] is True
        assert validation["schema"] == "data_models"
        assert validation["model_count"] == 1

    def test_collect_with_non_prd_phase_no_validation(
        self, mock_runner, workspace_context, agent_outcome
    ):
        """Test that non-PRD phases don't trigger validation"""
        swe_phase = PhaseDefinition(
            id="swe",
            agent="SWE",
            description="Implement code",
            outputs=[PhaseOutput(path=".astraforge/steps/04-swe/implementation.py")],
        )

        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="implementation.py\n", stderr=""),
            CommandResult(exit_code=0, stdout="def hello(): pass", stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, swe_phase, agent_outcome)

        # Check no validation
        assert "implementation.py" in artifacts
        assert "validation" not in artifacts["implementation.py"]

    def test_collect_with_prd_md_no_validation(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test that prd.md doesn't trigger validation (only JSON files)"""
        # Mock ls and file reads
        mock_runner.run.side_effect = [
            CommandResult(exit_code=0, stdout="prd.md\n", stderr=""),
            CommandResult(exit_code=0, stdout="# PRD\nContent", stderr=""),
        ]

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check no validation for .md files
        assert "prd.md" in artifacts
        assert "validation" not in artifacts["prd.md"]

    def test_collect_handles_missing_directory(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test collector handles missing phase directory gracefully"""
        # Mock ls command failure
        mock_runner.run.return_value = CommandResult(exit_code=1, stdout="", stderr="No such directory")

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Should still include diff
        assert "_diff" in artifacts
        assert len(artifacts) == 1

    def test_collect_always_includes_diff(
        self, mock_runner, workspace_context, prd_phase, agent_outcome
    ):
        """Test that diff is always included in artifacts"""
        # Mock empty directory
        mock_runner.run.return_value = CommandResult(exit_code=0, stdout="", stderr="")

        collector = ArtifactCollector(mock_runner)
        artifacts = collector.collect(workspace_context, prd_phase, agent_outcome)

        # Check diff included
        assert "_diff" in artifacts
        assert artifacts["_diff"]["content"] == agent_outcome.diff

    def test_list_directory_returns_empty_on_error(self, mock_runner):
        """Test _list_directory returns empty list on error"""
        mock_runner.run.side_effect = Exception("Command failed")

        collector = ArtifactCollector(mock_runner)
        result = collector._list_directory("container", "docker", "/path")

        assert result == []

    def test_read_file_returns_none_on_error(self, mock_runner):
        """Test _read_file returns None on error"""
        mock_runner.run.side_effect = Exception("Command failed")

        collector = ArtifactCollector(mock_runner)
        result = collector._read_file("container", "docker", "/path/file.txt")

        assert result is None

    def test_wrap_exec_docker(self, mock_runner):
        """Test command wrapping for Docker"""
        collector = ArtifactCollector(mock_runner)
        command = collector._wrap_exec("container-id", "docker", ["ls", "-la"])
        assert command == ["docker", "exec", "container-id", "ls", "-la"]

    @patch.dict("os.environ", {"K8S_NAMESPACE": "test-ns"})
    def test_wrap_exec_k8s(self, mock_runner):
        """Test command wrapping for Kubernetes"""
        collector = ArtifactCollector(mock_runner)
        command = collector._wrap_exec("pod-id", "k8s", ["ls", "-la"])
        assert command == ["kubectl", "exec", "-n", "test-ns", "pod-id", "--", "ls", "-la"]

    def test_wrap_exec_invalid_mode(self, mock_runner):
        """Test _wrap_exec raises error for invalid mode"""
        collector = ArtifactCollector(mock_runner)
        with pytest.raises(ValueError):
            collector._wrap_exec("id", "invalid", ["ls"])
