"""Artifact collection from phase execution"""

import hashlib
import logging
import os
from typing import Dict, Any, List, Optional

from astraforge.domain.models.workspace import WorkspaceContext
from astraforge.infrastructure.workspaces.codex import CommandRunner
from .dsl.schemas import PhaseDefinition
from .agents.base import AgentOutcome

logger = logging.getLogger(__name__)


class ArtifactCollector:
    """
    Collects artifacts from phase execution.

    Reads files from .astraforge/steps/{phase_id}/ directory and
    returns structured artifact data with content, path, and hash.
    """

    def __init__(self, runner: CommandRunner):
        self.runner = runner

    def collect(
        self,
        workspace: WorkspaceContext,
        phase: PhaseDefinition,
        outcome: AgentOutcome,
    ) -> Dict[str, Any]:
        """
        Collect artifacts from phase execution.

        Args:
            workspace: WorkspaceContext with container reference
            phase: PhaseDefinition describing expected outputs
            outcome: AgentOutcome from phase execution

        Returns:
            Dictionary mapping filename to artifact data
        """
        identifier = workspace.metadata.get("container")
        mode = workspace.mode

        # Build phase directory path
        phase_dir = f"{workspace.path}/.astraforge/steps/{self._phase_dir_name(phase)}"

        artifacts = {}

        try:
            # List files in phase directory
            files = self._list_directory(identifier, mode, phase_dir)

            for filename in files:
                if not filename or filename in [".", ".."]:
                    continue

                file_path = f"{phase_dir}/{filename}"

                # Read file content
                content = self._read_file(identifier, mode, file_path)

                if content is not None:
                    artifact_data = {
                        "path": file_path,
                        "content": content,
                        "hash": hashlib.sha256(content.encode()).hexdigest(),
                        "size_bytes": len(content.encode()),
                    }

                    # Validate PRD artifacts if this is the PRD phase
                    if phase.id == "prd" or "prd" in phase.id.lower():
                        validation_result = self._validate_prd_artifact(filename, content)
                        if validation_result:
                            artifact_data["validation"] = validation_result

                    artifacts[filename] = artifact_data

        except Exception as exc:
            logger.warning(f"Failed to collect artifacts from {phase_dir}: {exc}")

        # Always include outcome diff if available
        if outcome.diff:
            artifacts["_diff"] = {
                "path": "git diff",
                "content": outcome.diff,
                "hash": hashlib.sha256(outcome.diff.encode()).hexdigest(),
                "size_bytes": len(outcome.diff.encode()),
            }

        return artifacts

    def _phase_dir_name(self, phase: PhaseDefinition) -> str:
        """Generate phase directory name (e.g., '01-intake')"""
        # Try to infer phase number from outputs
        if phase.outputs:
            # Extract number from output path like ".astraforge/steps/01-intake/..."
            output_path = phase.outputs[0].path
            parts = output_path.split("/")
            for part in parts:
                if part.startswith("0") or part.startswith("1"):
                    return part

        # Fallback: use phase id
        return phase.id

    def _list_directory(self, identifier: str, mode: str, path: str) -> List[str]:
        """List files in directory"""
        try:
            command = self._wrap_exec(identifier, mode, ["ls", "-1", path])
            result = self.runner.run(command, allow_failure=True)
            if result.exit_code == 0:
                return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]
            return []
        except Exception:
            return []

    def _read_file(self, identifier: str, mode: str, path: str) -> str:
        """Read file content"""
        try:
            command = self._wrap_exec(identifier, mode, ["cat", path])
            result = self.runner.run(command, allow_failure=True)
            if result.exit_code == 0:
                return result.stdout
            return None
        except Exception:
            return None

    def _wrap_exec(self, identifier: str, mode: str, command: list):
        """Wrap command for execution in Docker or Kubernetes"""
        if mode == "docker":
            return ["docker", "exec", identifier] + command
        elif mode == "k8s":
            namespace = os.getenv("K8S_NAMESPACE", "default")
            return ["kubectl", "exec", "-n", namespace, identifier, "--"] + command
        else:
            raise ValueError(f"Unsupported workspace mode: {mode}")

    def _validate_prd_artifact(self, filename: str, content: str) -> Optional[Dict[str, Any]]:
        """
        Validate PRD artifacts against their schemas.

        Args:
            filename: Name of the artifact file
            content: File content as string

        Returns:
            Validation result dictionary or None if not applicable
        """
        try:
            # Import schemas (lazy import to avoid circular dependencies)
            from .schemas.prd import (
                validate_user_stories,
                validate_api_contract,
                validate_data_models,
            )

            # Determine which schema to validate against
            if filename == "user_stories.json":
                is_valid, result = validate_user_stories(content)
                if is_valid:
                    return {
                        "schema": "user_stories",
                        "valid": True,
                        "story_count": len(result.stories),
                        "epic": result.epic,
                    }
                else:
                    logger.warning(f"user_stories.json validation failed: {result}")
                    return {
                        "schema": "user_stories",
                        "valid": False,
                        "error": str(result),
                    }

            elif filename == "api_contract.json":
                is_valid, result = validate_api_contract(content)
                if is_valid:
                    return {
                        "schema": "api_contract",
                        "valid": True,
                        "endpoint_count": len(result.endpoints),
                        "version": result.version,
                    }
                else:
                    logger.warning(f"api_contract.json validation failed: {result}")
                    return {
                        "schema": "api_contract",
                        "valid": False,
                        "error": str(result),
                    }

            elif filename == "data_models.json":
                is_valid, result = validate_data_models(content)
                if is_valid:
                    return {
                        "schema": "data_models",
                        "valid": True,
                        "model_count": len(result.models),
                        "version": result.version,
                    }
                else:
                    logger.warning(f"data_models.json validation failed: {result}")
                    return {
                        "schema": "data_models",
                        "valid": False,
                        "error": str(result),
                    }

            # No validation needed for other files (e.g., prd.md, backlog.yaml)
            return None

        except Exception as exc:
            logger.error(f"Error validating PRD artifact {filename}: {exc}")
            return {
                "schema": "unknown",
                "valid": False,
                "error": f"Validation error: {exc}",
            }
