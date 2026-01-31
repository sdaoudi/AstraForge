"""Unit tests for DSL parser"""

import pytest
from astraforge.devfactory.dsl.parser import WorkflowParser
from astraforge.devfactory.dsl.schemas import PhaseDefinition, WorkflowDefaults


class TestWorkflowParser:
    """Test YAML workflow parser"""

    def test_parse_minimal_workflow(self):
        """Test parsing a minimal workflow"""
        yaml_content = """
version: "0.1"
name: "test-workflow"
description: "Test workflow"

defaults:
  validation_mode: "yolo"

steps:
  - id: "step1"
    agent: "test-agent"
    description: "Test step"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        assert workflow.name == "test-workflow"
        assert workflow.version == "0.1"
        assert workflow.description == "Test workflow"
        assert workflow.defaults.validation_mode == "yolo"
        assert len(workflow.steps) == 1
        assert workflow.steps[0].id == "step1"
        assert workflow.steps[0].agent == "test-agent"

    def test_parse_workflow_with_transitions(self):
        """Test parsing workflow with state machine transitions"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

steps:
  - id: "step1"
    agent: "agent1"
    on_success: "step2"
    on_failure: "step1"
    failure_condition:
      check: "test_exit_code"
      operator: "!="
      value: 0

  - id: "step2"
    agent: "agent2"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        step1 = workflow.steps[0]
        assert step1.on_success == "step2"
        assert step1.on_failure == "step1"
        assert step1.failure_condition is not None
        assert step1.failure_condition.check == "test_exit_code"
        assert step1.failure_condition.operator == "!="
        assert step1.failure_condition.value == 0

    def test_parse_workflow_with_custom_runtime(self):
        """Test parsing workflow with custom runtime and model"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

defaults:
  runtime: "codex"
  model: "gpt-4"
  provider: "openai"

steps:
  - id: "step1"
    agent: "agent1"
    runtime: "claude-code"
    model: "claude-sonnet-4.5"
    provider: "anthropic"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        # Defaults
        assert workflow.defaults.runtime == "codex"
        assert workflow.defaults.model == "gpt-4"
        assert workflow.defaults.provider == "openai"

        # Step override
        step1 = workflow.steps[0]
        assert step1.runtime == "claude-code"
        assert step1.model == "claude-sonnet-4.5"
        assert step1.provider == "anthropic"

    def test_parse_workflow_with_inputs_outputs(self):
        """Test parsing workflow with inputs and outputs"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

steps:
  - id: "step1"
    agent: "agent1"
    inputs:
      - type: "user_prompt"
        as: "prompt.md"
      - type: "codebase"
        include: ["**/*.py"]
        optional: true
    outputs:
      - path: ".astraforge/steps/01-step1/output.json"
        schema: "schemas/output.schema.json"
      - path: ".astraforge/steps/01-step1/report.md"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        step1 = workflow.steps[0]
        assert len(step1.inputs) == 2
        assert step1.inputs[0].type == "user_prompt"
        assert step1.inputs[0].as_ == "prompt.md"
        assert step1.inputs[1].type == "codebase"
        assert step1.inputs[1].include == ["**/*.py"]
        assert step1.inputs[1].optional is True

        assert len(step1.outputs) == 2
        assert step1.outputs[0].path == ".astraforge/steps/01-step1/output.json"
        assert step1.outputs[0].schema == "schemas/output.schema.json"

    def test_parse_missing_name_raises_error(self):
        """Test that missing name field raises ValueError"""
        yaml_content = """
version: "0.1"
description: "Test workflow"
steps: []
"""
        parser = WorkflowParser()
        with pytest.raises(ValueError, match="must have a 'name' field"):
            parser.parse(yaml_content)

    def test_parse_missing_step_id_raises_error(self):
        """Test that missing step id raises ValueError"""
        yaml_content = """
version: "0.1"
name: "test-workflow"
steps:
  - agent: "agent1"
    description: "Step without ID"
"""
        parser = WorkflowParser()
        with pytest.raises(ValueError, match="must have an 'id' field"):
            parser.parse(yaml_content)

    def test_get_phase_by_id(self):
        """Test get_phase method"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

steps:
  - id: "step1"
    agent: "agent1"
  - id: "step2"
    agent: "agent2"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        phase = workflow.get_phase("step1")
        assert phase is not None
        assert phase.id == "step1"
        assert phase.agent == "agent1"

        phase = workflow.get_phase("step2")
        assert phase is not None
        assert phase.id == "step2"

        phase = workflow.get_phase("nonexistent")
        assert phase is None
