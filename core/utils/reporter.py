"""Execution reporting, Rich tables, and GitHub Step Summary formatting."""

from __future__ import annotations

import io
import json
import logging
import os
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.table import Table

from core.constants import GITHUB_WEB_URL, PROVIDER_ORDER, README_PATH
from core.utils.injector import inject_block

logger = logging.getLogger(__name__)


@dataclass
class TaskResult:
    """Standardized execution feedback returned by every task."""

    task: str
    status: str
    items_processed: int = 0
    targets_updated: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def build_task_result(
    task: str,
    *,
    items_processed: int,
    targets_updated: list[str],
    dry_run: bool = False,
    skipped: bool = False,
    details: dict[str, Any] | None = None,
) -> TaskResult:
    """Determine task status from execution flags and mutated target list."""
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


def format_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a responsive Unicode table using Rich."""
    has_multiline = any('\n' in str(cell) for row in rows for cell in row)
    table = Table(
        box=box.ROUNDED,
        show_lines=len(rows) > 1 and has_multiline,
    )
    for header in headers:
        table.add_column(header, overflow='fold')
    for row in rows:
        table.add_row(*(str(cell) for cell in row))

    console = Console(file=io.StringIO(), width=105, force_terminal=False)
    console.print(table)
    return console.file.getvalue().rstrip()


def update_local_readme(
    new_block: str,
    start_marker: str,
    end_marker: str,
    *,
    dry_run: bool = False,
) -> bool:
    """Inject updated block into local README.md if content changed."""
    current_text = README_PATH.read_text(encoding='utf-8')
    updated_text = inject_block(
        current_text,
        new_block,
        start_marker,
        end_marker,
    )
    if updated_text == current_text:
        return False
    if dry_run:
        logger.info('[DRY-RUN] Would update %s', README_PATH.name)
        return True
    README_PATH.write_text(updated_text, encoding='utf-8')
    logger.info('Updated %s', README_PATH.name)
    return True


def print_stack_report(
    username: str,
    matched_records: list[dict[str, Any]],
    missing_icons: dict[str, list[str]],
) -> None:
    """Print grouped provider breakdown and unresolved topic tables."""
    by_provider: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in matched_records:
        by_provider[rec['provider']].append(rec)

    ordered_providers = [p for p in PROVIDER_ORDER if p in by_provider] + [
        p for p in by_provider if p not in PROVIDER_ORDER
    ]

    for idx, prov in enumerate(ordered_providers, start=1):
        recs = sorted(
            by_provider[prov],
            key=lambda x: (-x['count'], x['topic']),
        )
        rows = [
            [
                r['topic'],
                r['source'],
                r['color'],
                str(r['count']),
            ]
            for r in recs
        ]
        logger.info(
            '1.%d. Source %s (%d):\n%s',
            idx,
            prov,
            len(recs),
            format_table(['Topic', 'Source', 'Color', 'Repos'], rows),
        )

    if missing_icons:
        repo_to_missing: dict[str, list[str]] = defaultdict(list)
        for topic, repos in missing_icons.items():
            for repo in repos:
                repo_to_missing[repo].append(topic)

        rows = [
            [
                f'{GITHUB_WEB_URL}/{username}/{repo}',
                ', '.join(sorted(topics)),
            ]
            for repo, topics in sorted(repo_to_missing.items())
        ]
        logger.info(
            'Repositories with missing icons (%d):\n%s',
            len(rows),
            format_table(['Repository URL', 'Missing Topics'], rows),
        )


def _resolve_target_url(target: str) -> str:
    """Resolve an updated target identifier into a full GitHub URL."""
    if target.startswith('configs/'):
        return f'{GITHUB_WEB_URL}/briliov/gh-readme-hub/blob/master/{target}'
    repo = target.removesuffix('/README.md')
    return f'{GITHUB_WEB_URL}/briliov/{repo}#readme'


def _format_target_md_link(target: str) -> str:
    """Format an updated target as a clickable Markdown link."""
    return f'[`{target}`]({_resolve_target_url(target)})'


def write_github_step_summary(results: list[TaskResult]) -> None:
    """Append a Markdown execution report with links to GITHUB_STEP_SUMMARY."""
    summary_path = os.getenv('GITHUB_STEP_SUMMARY')
    if not summary_path:
        return

    lines = ['## Profile Hub Execution Report', '']
    if not results:
        lines.append('_No synchronization tasks executed._')
    else:
        lines.extend(
            [
                '| Task | Status | Processed | Updated Targets (Links) |',
                '| :--- | :--- | :---: | :--- |',
            ]
        )
        for res in results:
            targets = (
                '<br>'.join(_format_target_md_link(t) for t in res.targets_updated)
                if res.targets_updated
                else '-'
            )
            lines.append(
                f'| `{res.task}` | **{res.status.upper()}** '
                f'| {res.items_processed} | {targets} |',
            )
        lines.append('')
        for res in results:
            tb = res.details.get('traceback')
            if tb:
                lines.extend(
                    [
                        f'### Traceback: `{res.task}`',
                        '```python',
                        str(tb).strip(),
                        '```',
                        '',
                    ]
                )

    with Path(summary_path).open('a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def print_execution_summary(
    results: list[TaskResult],
    *,
    as_json: bool = False,
) -> None:
    """Emit execution feedback to GITHUB_STEP_SUMMARY, stdout JSON, or stderr."""
    write_github_step_summary(results)
    if as_json:
        print(json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=False))
        return

    if not results:
        logger.info('No tasks were executed.')
        return

    rows = [
        [
            r.task,
            r.status.upper(),
            str(r.items_processed),
            '\n'.join(_resolve_target_url(t) for t in r.targets_updated)
            if r.targets_updated
            else '-',
        ]
        for r in results
    ]
    logger.info(
        'Sync execution summary:\n%s',
        format_table(['Task', 'Status', 'Processed', 'Updated Targets (Links)'], rows),
    )


@dataclass
class RichColumnSpec:
    """Declarative column layout specification for Rich console tables."""

    header: str
    style: str = 'white'
    justify: str = 'left'
    no_wrap: bool = False
    width: int | None = None
    max_width: int | None = None
    ratio: int | None = None
    overflow: str = 'fold'


def print_rich_table(
    *,
    title: str,
    columns: list[RichColumnSpec],
    rows: list[list[str]],
    show_lines: bool = True,
    expand: bool = True,
) -> None:
    """Render a styled Rich table directly to stdout."""
    table = Table(
        title=title,
        box=box.ROUNDED,
        show_lines=show_lines,
        expand=expand,
        header_style='bold cyan',
    )
    for col in columns:
        table.add_column(
            col.header,
            style=col.style,
            justify=col.justify,  # type: ignore[arg-type]
            no_wrap=col.no_wrap,
            width=col.width,
            max_width=col.max_width,
            ratio=col.ratio,
            overflow=col.overflow,  # type: ignore[arg-type]
        )
    for row in rows:
        table.add_row(*row)
    Console().print(table)
