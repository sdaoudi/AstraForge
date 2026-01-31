"""Shared workspace utility functions for command execution wrapping.

These utilities are used by both orchestrators and agent wrappers to execute
commands inside Docker containers or Kubernetes pods.
"""

import os
import shlex
from typing import List


def wrap_exec_command(
    identifier: str,
    mode: str,
    command: List[str],
    cwd: str = None,
    env_vars: dict = None,
) -> List[str]:
    """
    Wrap a command for execution in Docker or Kubernetes workspace.

    Args:
        identifier: Container ID (docker) or pod name (k8s)
        mode: "docker" or "k8s"
        command: Command to execute as list of strings
        cwd: Optional working directory
        env_vars: Optional environment variables dict

    Returns:
        Wrapped command ready for subprocess execution

    Raises:
        ValueError: If mode is not supported
    """
    if mode == "docker":
        exec_cmd = ["docker", "exec"]

        # Add working directory
        if cwd:
            exec_cmd.extend(["-w", cwd])

        # Add environment variables
        if env_vars:
            for key, value in env_vars.items():
                exec_cmd.extend(["-e", f"{key}={value}"])

        # Add container and command
        exec_cmd.append(identifier)
        exec_cmd.extend(command)
        return exec_cmd

    elif mode == "k8s":
        namespace = os.getenv("K8S_NAMESPACE", "default")
        exec_cmd = ["kubectl", "exec", "-n", namespace, identifier]

        # Add environment variables
        if env_vars:
            for key, value in env_vars.items():
                exec_cmd.extend(["--env", f"{key}={value}"])

        exec_cmd.append("--")

        # Handle working directory
        if cwd:
            # For k8s, wrap command in sh -c with cd
            shell_cmd = f"cd {shlex.quote(cwd)} && {shlex.join(command)}"
            exec_cmd.extend(["sh", "-c", shell_cmd])
        else:
            exec_cmd.extend(command)

        return exec_cmd

    else:
        raise ValueError(f"Unsupported workspace mode: {mode}")


def wrap_docker_exec(identifier: str, command: List[str], cwd: str = None) -> List[str]:
    """Convenience function for Docker-only execution."""
    return wrap_exec_command(identifier, "docker", command, cwd=cwd)


def wrap_k8s_exec(identifier: str, command: List[str], cwd: str = None) -> List[str]:
    """Convenience function for Kubernetes-only execution."""
    return wrap_exec_command(identifier, "k8s", command, cwd=cwd)
