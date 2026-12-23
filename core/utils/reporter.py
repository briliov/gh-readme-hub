"""Console reporting, structured task feedback, and README persistence."""

from __future__ import annotations

import json
import logging
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any

from rich import box
from rich.console import Console
from rich.table import Table

from core.constants import GITHUB_WEB_URL, PROVIDER_ORDER, README_PATH
from core.utils.injector import inject_block

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TaskResult:
    """Structured execution feedback returned by each synchronization task."""

    task: str
    status: str
    items_processed: int = 0
    targets_updated: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def format_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a responsive Unicode table using Rich."""
    table = Table(box=box.ROUNDED, show_lines=len(rows) > 1 and any(
        '\n' in str(cell) for row in rows for cell in row
    ))
    for header in headers:
        table.add_column(header, overflow='fold')
    for row in rows:
        table.add_row(*(str(cell) for cell in row))

    console = Console(record=True, width=100, force_terminal=False)
    console.print(table)
    return console.export_text().rstrip()


def build_task_result(
    task: str,
    *,
    items_processed: int,
    targets_updated: list[str],
    dry_run: bool = False,
    skipped: bool = False,
    details: dict[str, Any] | None = None,
) -> TaskResult:
    """Build a standardized TaskResult with resolved execution status."""
    if skipped:
        status = 'skipped'
    elif dry_run:
        status = 'dry_run'
    elif targets_updated:
        status = 'updated'
    else:
        status = 'unchanged'

    return TaskResult(
        task=task,
        status=status,
        items_processed=items_processed,
        targets_updated=targets_updated,
        details=details or {},
    )


def print_execution_summary(
    results: list[TaskResult],
    *,
    as_json: bool = False,
) -> None:
    """Output structured feedback table or raw JSON for downstream parsing."""
    if as_json:
        payload = [asdict(res) for res in results]
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + '\n')
        return

    if not results:
        logger.info('No tasks executed.')
        return

    rows = [
        [
            res.task,
            res.status.upper(),
            res.items_processed,
            ', '.join(res.targets_updated) if res.targets_updated else '-',
        ]
        for res in results
    ]
    logger.info(
        'Sync execution summary:\n%s',
        format_table(['Task', 'Status', 'Processed', 'Updated Targets'], rows),
    )


def print_stack_report(
    username: str,
    matched_records: list[dict[str, Any]],
    missing_icons: dict[str, list[str]],
) -> None:
    """Log formatted summary tables of resolved and missing stack icons."""
    by_provider: dict[str, list[list[Any]]] = defaultdict(list)
    for rec in matched_records:
        by_provider[rec['provider']].append(
            [rec['topic'], rec['source'], rec['color'], rec['count']],
        )

    idx = 1
    for provider in PROVIDER_ORDER:
        rows = by_provider.get(provider)
        if not rows:
            continue
        logger.info(
            '1.%d. Source %s (%d items):\n%s',
            idx,
            provider,
            len(rows),
            format_table(['Topic', 'File', 'Color / Format', 'Repos'], rows),
        )
        idx += 1

    if missing_icons:
        missing_rows: list[list[str]] = []
        repo_to_missing: dict[str, list[str]] = defaultdict(list)
        for topic, repos in missing_icons.items():
            urls = '\n'.join(f'{GITHUB_WEB_URL}/{username}/{r}' for r in repos)
            missing_rows.append([topic, urls])
            for repo in repos:
                repo_to_missing[repo].append(topic)

        repo_rows = [
            [f'{GITHUB_WEB_URL}/{username}/{repo}', ', '.join(sorted(topics))]
            for repo, topics in sorted(repo_to_missing.items())
        ]
        logger.warning(
            '2. Topics without icons (%d items):\n%s',
            len(missing_rows),
            format_table(['Topic', 'Repositories'], missing_rows),
        )
        logger.warning(
            '3. Repositories with missing icons (%d items):\n%s',
            len(repo_rows),
            format_table(['Repository URL', 'Missing Topics'], repo_rows),
        )


def update_local_readme(
    rendered_block: str,
    start_marker: str,
    end_marker: str,
    *,
    dry_run: bool = False,
) -> bool:
    """Inject rendered HTML block into local README.md between markers."""
    content = README_PATH.read_text(encoding='utf-8')
    updated = inject_block(content, rendered_block, start_marker, end_marker)

    if updated == content:
        logger.info('No changes detected for %s.', start_marker)
        return False

    if dry_run:
        logger.info(
            '[DRY-RUN] Block %s:\n%s', start_marker, rendered_block,
        )
        return True

    README_PATH.write_text(updated, encoding='utf-8')
    logger.info('README.md updated for %s.', start_marker)
    return True
