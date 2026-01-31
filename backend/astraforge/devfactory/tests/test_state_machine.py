"""Unit tests for state machine"""

import pytest
from unittest.mock import Mock

from astraforge.domain.models.request import Request, RequestPayload, RequestState
from astraforge.devfactory.state_machine import StateMachine
from astraforge.devfactory.dsl.parser import WorkflowParser
from astraforge.devfactory.agents.base import AgentOutcome


class TestStateMachine:
    """Test state machine phase transitions"""

    def test_linear_flow(self):
        """Test linear phase progression"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

steps:
  - id: "step1"
    agent: "agent1"
  - id: "step2"
    agent: "agent2"
  - id: "step3"
    agent: "agent3"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={"pipeline": {"visited_phases": []}},
        )

        stream = Mock()
        sm = StateMachine(workflow, request, stream)

        # Step 1 -> Step 2
        outcome = AgentOutcome(status="completed", exit_code=0, history="", final_message="")
        next_phase = sm.get_next_phase(workflow.steps[0], outcome, {})
        assert next_phase == "step2"

        # Step 2 -> Step 3
        next_phase = sm.get_next_phase(workflow.steps[1], outcome, {})
        assert next_phase == "step3"

        # Step 3 -> None (end)
        next_phase = sm.get_next_phase(workflow.steps[2], outcome, {})
        assert next_phase is None

    def test_conditional_transition_success(self):
        """Test conditional transition on success"""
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

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={"pipeline": {"visited_phases": []}},
        )

        stream = Mock()
        sm = StateMachine(workflow, request, stream)

        # Success case: exit code = 0, should go to step2
        outcome = AgentOutcome(status="completed", exit_code=0, history="", final_message="")
        artifacts = {"test_exit_code": 0}

        next_phase = sm.get_next_phase(workflow.steps[0], outcome, artifacts)
        assert next_phase == "step2"

    def test_conditional_transition_failure_loop_back(self):
        """Test conditional transition loops back on failure"""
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

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={"pipeline": {"visited_phases": []}},
        )

        stream = Mock()
        sm = StateMachine(workflow, request, stream)

        # Failure case: exit code != 0, should loop back to step1
        outcome = AgentOutcome(status="failed", exit_code=1, history="", final_message="")
        artifacts = {"test_exit_code": 1}

        next_phase = sm.get_next_phase(workflow.steps[0], outcome, artifacts)
        assert next_phase == "step1"  # Loop back

    def test_evaluate_condition_greater_than(self):
        """Test condition evaluation with > operator"""
        yaml_content = """
version: "0.1"
name: "test-workflow"

steps:
  - id: "step1"
    agent: "agent1"
    on_success: "step2"
    on_failure: "step1"
    failure_condition:
      check: "vulnerabilities_count"
      operator: ">"
      value: 0

  - id: "step2"
    agent: "agent2"
"""
        parser = WorkflowParser()
        workflow = parser.parse(yaml_content)

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={"pipeline": {"visited_phases": []}},
        )

        stream = Mock()
        sm = StateMachine(workflow, request, stream)

        # Case with vulnerabilities
        outcome = AgentOutcome(status="completed", exit_code=0, history="", final_message="")
        artifacts = {
            "sast_report.json": {
                "content": '{"vulnerabilities": [{"id": "CVE-123"}]}'
            }
        }

        next_phase = sm.get_next_phase(workflow.steps[0], outcome, artifacts)
        assert next_phase == "step1"  # Loop back (has vulnerabilities)

        # Case without vulnerabilities
        artifacts = {
            "sast_report.json": {
                "content": '{"vulnerabilities": []}'
            }
        }

        next_phase = sm.get_next_phase(workflow.steps[0], outcome, artifacts)
        assert next_phase == "step2"  # Continue (no vulnerabilities)

    def test_visited_phases_tracking(self):
        """Test that visited phases are tracked"""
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

        request = Request(
            id="test-123",
            user_id="user-1",
            tenant_id="tenant-1",
            source="test",
            sender="test@example.com",
            payload=RequestPayload(title="Test", description="Test", context={}),
            metadata={"pipeline": {"visited_phases": []}},
        )

        stream = Mock()
        sm = StateMachine(workflow, request, stream)

        outcome = AgentOutcome(status="completed", exit_code=0, history="", final_message="")

        # Execute step1
        sm.get_next_phase(workflow.steps[0], outcome, {})
        assert "step1" in request.metadata["pipeline"]["visited_phases"]

        # Execute step2
        sm.get_next_phase(workflow.steps[1], outcome, {})
        assert "step2" in request.metadata["pipeline"]["visited_phases"]
        assert len(request.metadata["pipeline"]["visited_phases"]) == 2
