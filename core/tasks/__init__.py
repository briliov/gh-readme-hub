"""Isolated synchronization task registry and execution contract."""

from __future__ import annotations

from typing import Any, Protocol

from core.tasks import projects, repos, stack
from core.utils.reporter import TaskResult


class TaskProtocol(Protocol):
    """Strict interface contract every task runner must satisfy."""

    def __call__(
        self,
        *,
        dry_run: bool = False,
        **kwargs: Any,
    ) -> TaskResult:
        """Execute task logic and return standardized TaskResult feedback."""


TASKS: dict[str, TaskProtocol] = {
    'stack': stack.run,
    'projects': projects.run,
    'repos': repos.run,
}
