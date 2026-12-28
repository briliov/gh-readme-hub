"""Unified CLI dispatcher for profile synchronization tasks."""

from __future__ import annotations

import argparse
import inspect
import logging
import sys
import traceback

import core  # noqa: F401
from core.report import (
    TaskResult,
    Verbosity,
    configure_report,
    emit_execution_summary,
    log_error,
    log_warn,
)
from core.tasks import TASKS, TaskProtocol
from core.tasks.repos import ReposQuery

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
        description='Sync GitHub profile and repo README sections.',
    )
    parser.add_argument(
        '--task',
        nargs='+',
        choices=['all', *sorted(TASKS.keys())] if TASKS else None,
        help='Specific task(s) to execute. Runs all tasks if omitted.',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview generated blocks without modifying files or repos.',
    )
    parser.add_argument(
        '--json-report',
        action='store_true',
        help='Print machine-readable JSON execution summary to stdout.',
    )

    repo_group = parser.add_argument_group('repos task filters')
    repo_group.add_argument(
        '--include',
        nargs='+',
        help='Keep repositories matching any name substring.',
    )
    repo_group.add_argument(
        '--exclude',
        nargs='+',
        help='Exclude repositories matching any name substring.',
    )
    repo_group.add_argument(
        '--type',
        nargs='+',
        choices=[
            'all',
            'public',
            'private',
            'sources',
            'forks',
            'archived',
            'templates',
            'mirrors',
        ],
        help='Filter by GitHub repository type.',
    )
    repo_group.add_argument(
        '--lang',
        nargs='+',
        help='Filter repositories by primary language (e.g. Python).',
    )
    repo_group.add_argument(
        '--topic',
        nargs='+',
        help='Filter repositories by GitHub topic.',
    )
    repo_group.add_argument(
        '--sort',
        help='GitHub API field to sort by (e.g. stargazers_count).',
    )
    repo_group.add_argument(
        '--limit',
        type=int,
        help='Maximum number of repositories to display.',
    )
    repo_group.add_argument(
        '--cols',
        nargs='+',
        help='Column IDs from repos.yml or raw GitHub API field names.',
    )
    repo_group.add_argument(
        '--no-filters',
        action='store_true',
        help='Ignore filter rules from configs/repos.yml.',
    )
    order_group = repo_group.add_mutually_exclusive_group()
    order_group.add_argument(
        '--asc',
        action='store_const',
        const=False,
        dest='descending',
        help='Sort results in ascending order (A-Z, 0-9).',
    )
    order_group.add_argument(
        '--desc',
        action='store_const',
        const=True,
        dest='descending',
        help='Sort results in descending order (Z-A, 9-0).',
    )
    return parser.parse_args()


def build_repos_query(args: argparse.Namespace) -> ReposQuery:
    """Build runtime query overrides from parsed CLI arguments."""
    return ReposQuery(
        include=args.include,
        exclude=args.exclude,
        repo_types=args.type,
        languages=args.lang,
        topics=args.topic,
        sort_by=args.sort,
        descending=args.descending,
        limit=args.limit,
        columns=args.cols,
        no_filters=args.no_filters,
    )


def run_single_task(
    task_name: str,
    runner: TaskProtocol,
    *,
    dry_run: bool,
    repos_query: ReposQuery | None = None,
) -> TaskResult:
    """Execute one task with structured logging and full traceback capture."""
    mode_label = 'DRY-RUN' if dry_run else 'LIVE'
    logger.info('=== [TASK: %s] START (%s) ===', task_name, mode_label)
    try:
        params = inspect.signature(runner).parameters
        kwargs = {'query': repos_query} if 'query' in params else {}
        result = runner(dry_run=dry_run, **kwargs)
    except Exception as exc:
        tb_str = traceback.format_exc()
        logger.error('[TASK: %s] FAILED: %s', task_name, exc)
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


def resolve_task_names(requested: list[str] | None) -> list[str]:
    "Expand requested task names into an ordered deduplicated list."
    if not requested or 'all' in requested:
        return list(TASKS.keys())
    ordered: list[str] = []
    for name in requested:
        if name not in ordered:
            ordered.append(name)
    return ordered


def main() -> None:
    "Parse CLI options, configure reporting, execute tasks, and emit report."
    args = parse_args()
    configure_report(
        verbosity=getattr(args, 'verbosity', Verbosity.NORMAL),
        json_mode=args.json_report,
    )

    if not TASKS:
        log_warn('No synchronization tasks registered in core.tasks.')
        emit_execution_summary([], as_json=args.json_report)
        return

    task_names = resolve_task_names(args.task)
    results: list[TaskResult] = []
    repos_query = ReposQuery(
        include=getattr(args, 'include', None),
        exclude=getattr(args, 'exclude', None),
        repo_types=getattr(args, 'repo_types', None),
        languages=getattr(args, 'languages', None),
        topics=getattr(args, 'topics', None),
        sort_by=getattr(args, 'sort_by', None),
        descending=getattr(args, 'descending', None),
        limit=getattr(args, 'limit', None),
        columns=getattr(args, 'columns', None),
        no_filters=getattr(args, 'no_filters', False),
    )

    for task_name in task_names:
        runner = TASKS.get(task_name)
        if runner is None:
            log_error('=== [TASK: %s] UNKNOWN TASK ===', task_name)
            results.append(
                TaskResult(
                    task=task_name,
                    status='failed',
                    details={'error': f'Unknown task: {task_name}'},
                ),
            )
            continue

        results.append(
            run_single_task(
                task_name,
                runner,
                dry_run=args.dry_run,
                repos_query=repos_query,
            ),
        )

    emit_execution_summary(results, as_json=args.json_report)
    if any(res.status == 'failed' for res in results):
        sys.exit(1)


if __name__ == '__main__':
    main()
