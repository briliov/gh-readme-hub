"""Unified CLI dispatcher for profile synchronization tasks."""

from __future__ import annotations

import argparse
import logging
import sys
import traceback

import core  # noqa: F401
from core.tasks import TASKS, TaskProtocol
from core.tasks.repos import ReposQuery
from core.tasks.repos import run as run_repos
from core.utils.reporter import TaskResult, print_execution_summary

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for task selection and output format."""
    parser = argparse.ArgumentParser(
        prog="profile-sync",
        description="Sync GitHub profile and repo README sections.",
    )
    parser.add_argument(
        "--task",
        nargs="+",
        choices=["all", *sorted(TASKS.keys())] if TASKS else None,
        help="Specific task(s) to execute. Runs all tasks if omitted.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview generated blocks without modifying files or repos.",
    )
    parser.add_argument(
        "--json-report",
        action="store_true",
        help="Print machine-readable JSON execution summary to stdout.",
    )

    repo_group = parser.add_argument_group("repos task filters")
    repo_group.add_argument(
        "--include",
        nargs="+",
        help="Keep repositories matching any name substring.",
    )
    repo_group.add_argument(
        "--exclude",
        nargs="+",
        help="Exclude repositories matching any name substring.",
    )
    repo_group.add_argument(
        "--type",
        nargs="+",
        choices=[
            "all",
            "public",
            "private",
            "sources",
            "forks",
            "archived",
            "templates",
            "mirrors",
        ],
        help="Filter by GitHub repository type.",
    )
    repo_group.add_argument(
        "--lang",
        nargs="+",
        help="Filter repositories by primary language (e.g. Python).",
    )
    repo_group.add_argument(
        "--topic",
        nargs="+",
        help="Filter repositories by GitHub topic.",
    )
    repo_group.add_argument(
        "--sort",
        help="GitHub API field to sort by (e.g. stargazers_count).",
    )
    repo_group.add_argument(
        "--limit",
        type=int,
        help="Maximum number of repositories to display.",
    )
    repo_group.add_argument(
        "--cols",
        nargs="+",
        help="Column IDs from repos.yml or raw GitHub API field names.",
    )
    repo_group.add_argument(
        "--no-filters",
        action="store_true",
        help="Ignore filter rules from configs/repos.yml.",
    )
    order_group = repo_group.add_mutually_exclusive_group()
    order_group.add_argument(
        "--asc",
        action="store_const",
        const=False,
        dest="descending",
        help="Sort results in ascending order (A-Z, 0-9).",
    )
    order_group.add_argument(
        "--desc",
        action="store_const",
        const=True,
        dest="descending",
        help="Sort results in descending order (Z-A, 9-0).",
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
    mode_label = "DRY-RUN" if dry_run else "LIVE"
    logger.info("=== [TASK: %s] START (%s) ===", task_name, mode_label)
    try:
        if task_name == "repos":
            result = run_repos(dry_run=dry_run, query=repos_query)
        else:
            result = runner(dry_run=dry_run)
    except Exception as exc:
        tb_str = traceback.format_exc()
        logger.error("[TASK: %s] FAILED: %s", task_name, exc)
        sys.stderr.write(
            f"::error title=Task [{task_name}] failed::"
            f"{type(exc).__name__}: {exc}\n",
        )
        return TaskResult(
            task=task_name,
            status="failed",
            details={
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": tb_str,
            },
        )

    logger.info(
        "=== [TASK: %s] DONE -> %s (processed=%d, updated=%s) ===",
        task_name,
        result.status.upper(),
        result.items_processed,
        ", ".join(result.targets_updated)
        if result.targets_updated
        else "none",
    )
    return result


def main() -> None:
    """Dispatch selected synchronization tasks and emit structured feedback."""
    args = parse_args()
    if not TASKS:
        logger.warning("No synchronization tasks registered in core.tasks.")
        print_execution_summary([], as_json=args.json_report)
        return

    selected = (
        list(TASKS.keys())
        if not args.task or "all" in args.task
        else args.task
    )
    repos_query = build_repos_query(args)
    results: list[TaskResult] = []
    has_failures = False

    for task_name in selected:
        if task_name not in TASKS:
            logger.error("=== [TASK: %s] UNKNOWN TASK ===", task_name)
            sys.stderr.write(f"::error title=Unknown task::{task_name}\n")
            results.append(
                TaskResult(
                    task=task_name,
                    status="failed",
                    details={"error": f"Unknown task name: {task_name}"},
                ),
            )
            has_failures = True
            continue

        result = run_single_task(
            task_name,
            TASKS[task_name],
            dry_run=args.dry_run,
            repos_query=repos_query,
        )
        if result.status == "failed":
            has_failures = True
        results.append(result)

    print_execution_summary(results, as_json=args.json_report)
    if has_failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
