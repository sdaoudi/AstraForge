"""
DevFactory: Multi-Agent Orchestration System for AstraForge

This module provides a workflow-driven pipeline system that orchestrates
multiple CLI agents (currently Codex only) through defined phases.

Key Components:
- orchestrator: MultiAgentWorkspaceOperator for pipeline execution
- agents: CLI agent wrappers (Codex implemented, Claude Code and Gemini placeholders)
- dsl: YAML workflow parser and validator
- state_machine: Phase transition logic with conditional flows
- approval: Human validation gate handler
- artifacts: Phase output collector
"""

__version__ = "0.1.0"
