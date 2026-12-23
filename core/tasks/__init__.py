"""Isolated synchronization task registry."""

from __future__ import annotations

from collections.abc import Callable

from core.utils.reporter import TaskResult

TaskRunner = Callable[..., TaskResult]

TASKS: dict[str, TaskRunner] = {}
