"""Unified CLI dispatcher for profile synchronization tasks."""

from __future__ import annotations

import argparse
import logging
import sys

from core.constants import REPO_ROOT

_BUILDERS_DIR = str(REPO_ROOT / 'builders')
if _BUILDERS_DIR not in sys.path:
    sys.path.insert(0, _BUILDERS_DIR)

from core.tasks import TASKS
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
        choices=sorted(TASKS.keys()) if TASKS else None,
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


def main() -> None:
    """Dispatch selected synchronization tasks and emit structured feedback."""
    args = parse_args()
    if not TASKS:
        logger.warning('No synchronization tasks registered in core.tasks.')
        print_execution_summary([], as_json=args.json_report)
        return

    selected = args.task if args.task else list(TASKS.keys())
    results: list[TaskResult] = []
    has_failures = False

    for task_name in selected:
        if task_name not in TASKS:
            logger.error('Unknown task: %s', task_name)
            results.append(
                TaskResult(
                    task=task_name,
                    status='failed',
                    details={'error': 'Unknown task name'},
                ),
            )
            has_failures = True
            continue

        logger.info('Starting task: %s (dry_run=%s)', task_name, args.dry_run)
        try:
            result = TASKS[task_name](dry_run=args.dry_run)
        except Exception as exc:
            logger.exception('Task %s failed', task_name)
            result = TaskResult(
                task=task_name,
                status='failed',
                details={'error': str(exc)},
            )
            has_failures = True

        results.append(result)
        logger.info(
            'Completed task: %s -> %s', task_name, result.status.upper(),
        )

    print_execution_summary(results, as_json=args.json_report)
    if has_failures:
        sys.exit(1)


if __name__ == '__main__':
    main()
