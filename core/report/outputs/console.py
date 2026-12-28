"Rich terminal rendering helpers for tables and execution summaries."

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rich import box
from rich.console import Console
from rich.table import Table

from core.report.logger import is_quiet

if TYPE_CHECKING:
    from core.report.outputs.ci import TaskResult


@dataclass
class RichColumnSpec:
    "Declarative column layout specification for Rich console tables."

    header: str
    style: str = 'white'
    justify: str = 'left'
    no_wrap: bool = False
    width: int | None = None
    max_width: int | None = None
    ratio: int | None = None
    overflow: str = 'fold'


def format_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    width: int = 120,
) -> str:
    "Render headers and rows into a clean Unicode table string."
    widths = [
        max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)
    ]
    top = '╭' + '┬'.join('─' * (w + 2) for w in widths) + '╮'
    mid = '├' + '┼'.join('─' * (w + 2) for w in widths) + '┤'
    bot = '╰' + '┴'.join('─' * (w + 2) for w in widths) + '╯'
    head_line = (
        '| ' + ' | '.join(str(h).ljust(widths[i]) for i, h in enumerate(headers)) + ' |'
    )
    body_lines = [
        '| ' + ' | '.join(str(c).ljust(widths[i]) for i, c in enumerate(row)) + ' |'
        for row in rows
    ]
    return '\n'.join([top, head_line, mid, *body_lines, bot])


def print_rich_table(
    *,
    title: str,
    columns: list[RichColumnSpec],
    rows: list[list[str]],
    show_lines: bool = True,
    expand: bool = True,
) -> None:
    "Render a styled Rich table directly to the active terminal console."
    if is_quiet():
        return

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


def print_console_summary(
    results: list[TaskResult],
    resolve_url_fn: object,
) -> None:
    "Render final execution summary table to the terminal."
    if not results:
        return

    resolve = resolve_url_fn  # type: ignore[assignment]
    columns = [
        RichColumnSpec(header='Task', style='bold white', no_wrap=True, width=14),
        RichColumnSpec(header='Status', style='cyan', no_wrap=True, width=12),
        RichColumnSpec(
            header='Processed',
            style='magenta',
            justify='right',
            no_wrap=True,
            width=11,
        ),
        RichColumnSpec(
            header='Updated Targets (Links)',
            style='white',
            ratio=1,
            overflow='fold',
        ),
    ]
    rows = [
        [
            r.task,
            r.status.upper(),
            str(r.items_processed),
            '\n'.join(resolve(t) for t in r.targets_updated)
            if r.targets_updated
            else '-',
        ]
        for r in results
    ]
    print_rich_table(
        title='Sync execution summary',
        columns=columns,
        rows=rows,
        show_lines=True,
        expand=True,
    )


def print_stack_report(
    username: str,
    matched_records: list[dict[str, str]],
    missing_icons: dict[str, list[str]],
) -> None:
    "Render verbose diagnostic tables for resolved and missing tech stack icons."
    by_source: dict[str, list[dict[str, str]]] = {}
    for rec in matched_records:
        by_source.setdefault(rec.get('source', 'Unknown'), []).append(rec)

    for source, items in sorted(by_source.items()):
        rows = [
            [
                item.get('topic', ''),
                item.get('label', ''),
                item.get('repos', ''),
            ]
            for item in items
        ]
        print_rich_table(
            title=f'Source {source} ({len(items)})',
            columns=[
                RichColumnSpec(header='Topic', style='bold white', width=22),
                RichColumnSpec(header='Badge Label', style='cyan', width=24),
                RichColumnSpec(header='Repositories', style='white', ratio=1),
            ],
            rows=rows,
        )

    if missing_icons:
        repo_missing: dict[str, list[str]] = {}
        for topic, repos in sorted(missing_icons.items()):
            for repo in repos:
                repo_missing.setdefault(repo, []).append(topic)

        rows = [
            [repo, ', '.join(sorted(topics))]
            for repo, topics in sorted(repo_missing.items())
        ]
        print_rich_table(
            title=f'Repositories with missing icons ({len(repo_missing)})',
            columns=[
                RichColumnSpec(header='Repository', style='bold yellow', width=32),
                RichColumnSpec(header='Missing Topics', style='white', ratio=1),
            ],
            rows=rows,
        )
