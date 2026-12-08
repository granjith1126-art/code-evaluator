from typing import Dict, Any
from app.core.config import settings
from app.sandbox.base import BaseSandbox, SandboxExecutionResult
from app.sandbox.docker_sandbox import DockerSandbox
from app.sandbox.subprocess_sandbox import SubprocessSandbox


class SandboxManager:
    def __init__(self):
        self.docker_sandbox = DockerSandbox(
            image_name=settings.DOCKER_IMAGE_NAME,
            max_output_bytes=settings.SANDBOX_MAX_OUTPUT_BYTES,
        )
        self.subprocess_sandbox = SubprocessSandbox(
            max_output_bytes=settings.SANDBOX_MAX_OUTPUT_BYTES,
        )

    def get_sandbox(self) -> BaseSandbox:
        mode = settings.SANDBOX_MODE.lower()

        if mode in ["docker", "fail_closed"]:
            return self.docker_sandbox

        if mode == "subprocess":
            return self.subprocess_sandbox

        # Auto mode:
        # In production, require container isolation (fail-closed if docker daemon unreachable)
        if settings.APP_ENV.lower() == "production":
            return self.docker_sandbox

        # In local development, prefer docker if running, fallback to subprocess
        if self.docker_sandbox.is_available():
            return self.docker_sandbox
        return self.subprocess_sandbox

    def is_docker_available(self) -> bool:
        return self.docker_sandbox.is_available()

    def get_effective_status(self) -> Dict[str, Any]:
        docker_ok = self.is_docker_available()
        sandbox = self.get_sandbox()
        if isinstance(sandbox, DockerSandbox):
            if docker_ok:
                return {
                    "sandbox_mode": "docker",
                    "docker_available": True,
                    "isolation_level": "container",
                    "sandbox_warning": None,
                }
            return {
                "sandbox_mode": "docker_fail_closed",
                "docker_available": False,
                "isolation_level": "fail_closed_unavailable",
                "sandbox_warning": (
                    "Docker isolation is required in the current configuration but the Docker daemon "
                    "is unavailable. Code execution is blocked (fail-closed)."
                ),
            }

        return {
            "sandbox_mode": "subprocess",
            "docker_available": docker_ok,
            "isolation_level": "limited_subprocess",
            "sandbox_warning": (
                "Running in host subprocess fallback mode (development only). "
                "Subprocess mode scrubs secrets and limits time/memory/output, but does NOT provide "
                "container filesystem, syscall, or network isolation. Enable Docker for untrusted code."
            ),
        }


sandbox_manager = SandboxManager()
