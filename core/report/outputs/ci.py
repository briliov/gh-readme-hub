"Machine-readable JSON and GitHub Actions Step Summary output helpers."

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from core.constants import GITHUB_WEB_URL, README_PATH
from core.report.logger import log_stage
from core.report.outputs.console import print_console_summary
from core.utils.injector import inject_block


@dataclass
class TaskResult:
    "Standardized execution feedback returned by every synchronization task."

    task: str
    status: str
    items_processed: int = 0
    targets_updated: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def build_task_result(
    task: str,
    *,
    items_processed: int = 0,
    targets_updated: list[str] | None = None,
    dry_run: bool = False,
    skipped: bool = False,
    details: dict[str, Any] | None = None,
) -> TaskResult:
    "Create a TaskResult with normalized status based on flags and changes."
    targets = targets_updated or []
    if skipped:
        status = 'skipped'
    elif dry_run:
        status = 'dry_run'
    elif targets:
        status = 'updated'
    else:
        status = 'unchanged'

    return TaskResult(
        task=task,
        status=status,
        items_processed=items_processed,
        targets_updated=targets,
        details=details or {},
    )


def update_local_readme(
    block_content: str,
    start_marker: str = '',
    end_marker: str = '',
    *,
    dry_run: bool = False,
) -> bool:
    "Inject block into local README.md if changed. Returns True if modified."
    if not README_PATH.exists():
        return False
    current = README_PATH.read_text(encoding='utf-8')
    updated = (
        inject_block(current, block_content, start_marker, end_marker)
        if start_marker and end_marker
        else block_content
    )
    if updated == current:
        return False
    if dry_run:
        log_stage('[DRY-RUN] Would update %s', README_PATH.name)
        return True
    README_PATH.write_text(updated, encoding='utf-8')
    log_stage('Updated %s', README_PATH.name)
    return True


def _resolve_target_url(target: str) -> str:
    "Convert internal target identifiers into clickable GitHub URLs."
    if target.startswith(('http://', 'https://')):
        return target
    if target.endswith('/README.md'):
        repo_slug = target.removesuffix('/README.md')
        return f'{GITHUB_WEB_URL}/{repo_slug}#readme'
    if '/' in target:
        parts = target.split('/', 2)
        if len(parts) == 3:
            owner, repo, file_path = parts
            return f'{GITHUB_WEB_URL}/{owner}/{repo}/blob/master/{file_path}'
    return target


def write_github_step_summary(results: list[TaskResult]) -> None:
    "Append a Markdown summary table to GITHUB_STEP_SUMMARY when running in CI."
    summary_file = os.getenv('GITHUB_STEP_SUMMARY')
    if not summary_file or not results:
        return

    lines = [
        '## GitHub Profile Sync Report',
        '',
        '| Task | Status | Processed | Updated Targets |',
        '| :--- | :--- | :---: | :--- |',
    ]
    for res in results:
        if res.targets_updated:
            links = [f'[{t}]({_resolve_target_url(t)})' for t in res.targets_updated]
            targets = '<br>'.join(links)
        else:
            targets = '-'
        lines.append(
            f'| `{res.task}` | **{res.status.upper()}** '
            f'| {res.items_processed} | {targets} |',
        )
    lines.append('')

    summary_path = Path(summary_file)
    with summary_path.open('a', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')


def emit_execution_summary(
    results: list[TaskResult],
    *,
    as_json: bool = False,
) -> None:
    "Route execution summary to CI summary, JSON stdout, or Rich console."
    write_github_step_summary(results)
    if as_json:
        sys.stdout.write(
            json.dumps(
                [asdict(r) for r in results],
                indent=2,
                ensure_ascii=False,
            )
            + '\n',
        )
        return

    if not results:
        log_stage('No tasks were executed.')
        return

    print_console_summary(results, _resolve_target_url)
