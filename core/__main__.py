"""Unified CLI dispatcher for profile synchronization tasks."""

from __future__ import annotations

import argparse
import logging
import sys
import traceback

import core  # noqa: F401
from core.tasks import TASKS, TaskProtocol
from core.utils.reporter import TaskResult, print_execution_summary

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for task selection and output format."""
    parser = argparse.ArgumentParser(
        prog='profile-sync',
        description='Synchronize GitHub profile and repository README sections.',
    )
    parser.add_argument(
        '--task',
        nargs='+',
        choices=['all', *sorted(TASKS.keys())] if TASKS else None,
        help='Specific task(s) to execute. Runs all registered tasks if omitted.',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview generated blocks without modifying files or remote repos.',
    )
    parser.add_argument(
        '--json-report',
        action='store_true',
        help='Print machine-readable JSON execution summary to stdout.',
    )
    return parser.parse_args()


def run_single_task(
    task_name: str,
    runner: TaskProtocol,
    *,
    dry_run: bool,
) -> TaskResult:
    """Execute one task with structured logging and full traceback capture."""
    mode_label = 'DRY-RUN' if dry_run else 'LIVE'
    logger.info('=== [TASK: %s] START (%s) ===', task_name, mode_label)
    try:
        result = runner(dry_run=dry_run)
    except Exception as exc:
        tb_str = traceback.format_exc()
        logger.error('=== [TASK: %s] FAILED: %s ===\n%s', task_name, exc, tb_str)
        sys.stderr.write(
            f'::error title=Task [{task_name}] failed::{type(exc).__name__}: {exc}\n',
        )
        return TaskResult(
            task=task_name,
            status='failed',
            details={
                'error': f'{type(exc).__name__}: {exc}',
                'traceback': tb_str,
            },
        )

    logger.info(
        '=== [TASK: %s] DONE -> %s (processed=%d, updated=%s) ===',
        task_name,
        result.status.upper(),
        result.items_processed,
        ', '.join(result.targets_updated) if result.targets_updated else 'none',
    )
    return result


def main() -> None:
    """Dispatch selected synchronization tasks and emit structured feedback."""
    args = parse_args()
    if not TASKS:
        logger.warning('No synchronization tasks registered in core.tasks.')
        print_execution_summary([], as_json=args.json_report)
        return

    selected = (
        list(TASKS.keys())
        if not args.task or 'all' in args.task
        else args.task
    )
    results: list[TaskResult] = []
    has_failures = False

    for task_name in selected:
        if task_name not in TASKS:
            logger.error('=== [TASK: %s] UNKNOWN TASK ===', task_name)
            sys.stderr.write(f'::error title=Unknown task::{task_name}\n')
            results.append(
                TaskResult(
                    task=task_name,
                    status='failed',
                    details={'error': f'Unknown task name: {task_name}'},
                ),
            )
            has_failures = True
            continue

        result = run_single_task(task_name, TASKS[task_name], dry_run=args.dry_run)
        if result.status == 'failed':
            has_failures = True
        results.append(result)

    print_execution_summary(results, as_json=args.json_report)
    if has_failures:
        sys.exit(1)


if __name__ == '__main__':
    main()
