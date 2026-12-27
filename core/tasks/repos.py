"""Declarative repository audit task driven by YAML column definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml
from rich import box
from rich.console import Console
from rich.table import Table

from core.constants import REPOS_CONFIG_PATH
from core.utils.github import fetch_user_repositories, get_username
from core.utils.reporter import TaskResult, build_task_result

DEFAULT_EMPTY_CELL: str = '[dim]—[/dim]'


@dataclass
class ColumnDef:
    """Declarative column schema parsed from configs/repos.yml."""

    id: str
    field: str
    header: str
    col_type: str = 'text'
    style: str = 'white'
    justify: str = 'left'
    no_wrap: bool = False
    empty: str = DEFAULT_EMPTY_CELL
    separator: str = ', '
    prefix: str = ''
    suffix: str = ''


@dataclass
class ReposQuery:
    """Runtime filter and display overrides passed via CLI."""

    include: list[str] | None = None
    exclude: list[str] | None = None
    languages: list[str] | None = None
    topics: list[str] | None = None
    sort_by: str | None = None
    limit: int | None = None
    columns: list[str] | None = None
    no_filters: bool = False
    include_archived: bool | None = None


@dataclass
class ReposConfig:
    """Normalized configuration loaded from configs/repos.yml."""

    title: str = 'GitHub Repositories Overview'
    columns: list[ColumnDef] = field(default_factory=list)
    sort_by: str = 'stargazers_count'
    descending: bool = True
    show_lines: bool = True
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    include_archived: bool = False
    limit: int | None = None


def parse_column(raw_col: dict[str, Any]) -> ColumnDef:
    """Parse a single column definition dictionary from YAML."""
    col_id = str(raw_col.get('id') or raw_col.get('field') or '')
    api_field = str(raw_col.get('field') or col_id)
    header = str(raw_col.get('header') or col_id.replace('_', ' ').title())
    return ColumnDef(
        id=col_id,
        field=api_field,
        header=header,
        col_type=str(raw_col.get('type') or 'text'),
        style=str(raw_col.get('style') or 'white'),
        justify=str(raw_col.get('justify') or 'left'),
        no_wrap=bool(raw_col.get('no_wrap', False)),
        empty=str(raw_col.get('empty') or DEFAULT_EMPTY_CELL),
        separator=str(raw_col.get('separator') or ', '),
        prefix=str(raw_col.get('prefix') or ''),
        suffix=str(raw_col.get('suffix') or ''),
    )


def load_repos_config() -> ReposConfig:
    """Load display schema and filter rules from configs/repos.yml."""
    if not REPOS_CONFIG_PATH.is_file():
        return ReposConfig()

    raw = yaml.safe_load(REPOS_CONFIG_PATH.read_text(encoding='utf-8')) or {}
    disp = raw.get('display') or {}
    flt = raw.get('filters') or {}

    raw_cols = disp.get('columns') or []
    columns = [
        parse_column(item)
        for item in raw_cols
        if isinstance(item, dict) and (item.get('id') or item.get('field'))
    ]

    return ReposConfig(
        title=str(disp.get('title') or 'GitHub Repositories Overview'),
        columns=columns,
        sort_by=str(disp.get('sort_by') or 'stargazers_count'),
        descending=bool(disp.get('descending', True)),
        show_lines=bool(disp.get('show_lines', True)),
        include=[str(x).lower() for x in (flt.get('include') or [])],
        exclude=[str(x).lower() for x in (flt.get('exclude') or [])],
        languages=[str(x).lower() for x in (flt.get('languages') or [])],
        topics=[str(x).lower() for x in (flt.get('topics') or [])],
        include_archived=bool(flt.get('include_archived', False)),
        limit=flt.get('limit'),
    )


def apply_overrides(cfg: ReposConfig, query: ReposQuery | None) -> ReposConfig:
    """Merge runtime CLI overrides into loaded YAML configuration."""
    if query is None:
        return cfg

    if query.no_filters:
        cfg.include = []
        cfg.exclude = []
        cfg.languages = []
        cfg.topics = []
        cfg.include_archived = True
        cfg.limit = None

    if query.include is not None:
        cfg.include = [x.lower() for x in query.include]
    if query.exclude is not None:
        cfg.exclude = [x.lower() for x in query.exclude]
    if query.languages is not None:
        cfg.languages = [x.lower() for x in query.languages]
    if query.topics is not None:
        cfg.topics = [x.lower() for x in query.topics]
    if query.sort_by is not None:
        cfg.sort_by = query.sort_by
    if query.limit is not None:
        cfg.limit = query.limit
    if query.include_archived is not None:
        cfg.include_archived = query.include_archived
    if query.columns is not None:
        existing = {col.id: col for col in cfg.columns}
        cfg.columns = [
            existing[col_id]
            if col_id in existing
            else ColumnDef(
                id=col_id,
                field=col_id,
                header=col_id.replace('_', ' ').title(),
            )
            for col_id in query.columns
        ]

    return cfg


def resolve_field(data: dict[str, Any], path: str) -> Any:
    """Resolve top-level or dot-separated nested keys in repository dict."""
    current: Any = data
    for part in path.split('.'):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def format_cell(repo: dict[str, Any], col: ColumnDef) -> str:
    """Format a repository field according to its declarative ColumnDef."""
    val = resolve_field(repo, col.field)

    if val is None or val == '' or val == []:
        return col.empty

    if col.col_type == 'list' and isinstance(val, list):
        items = [str(item) for item in val if item is not None]
        rendered = col.separator.join(items) if items else ''
    elif col.col_type == 'date':
        rendered = str(val)[:10]
    elif col.col_type == 'bool':
        rendered = 'Yes' if bool(val) else 'No'
    elif col.col_type == 'size_kb':
        kb = int(val)
        rendered = f'{kb / 1024:.1f} MB' if kb >= 1024 else f'{kb} KB'
    else:
        rendered = str(val).strip()

    if not rendered:
        return col.empty
    return f'{col.prefix}{rendered}{col.suffix}'


def filter_repositories(
    repos: list[dict[str, Any]],
    cfg: ReposConfig,
) -> list[dict[str, Any]]:
    """Filter and sort repository items according to active config."""
    matched: list[dict[str, Any]] = []
    for repo in repos:
        if not cfg.include_archived and repo.get('archived'):
            continue

        name = str(repo.get('name', '')).lower()
        lang = str(repo.get('language') or '').lower()
        topics = [str(t).lower() for t in (repo.get('topics') or [])]

        if cfg.include and not any(pat in name for pat in cfg.include):
            continue
        if cfg.exclude and any(pat in name for pat in cfg.exclude):
            continue
        if cfg.languages and lang not in cfg.languages:
            continue
        if cfg.topics and not any(t in topics for t in cfg.topics):
            continue

        matched.append(repo)

    def sort_key(item: dict[str, Any]) -> tuple[int, Any]:
        raw_val = resolve_field(item, cfg.sort_by)
        if raw_val is None:
            return (1, '')
        if isinstance(raw_val, (int, float)):
            return (0, raw_val)
        return (0, str(raw_val).lower())

    matched.sort(key=sort_key, reverse=cfg.descending)

    if cfg.limit is not None and cfg.limit > 0:
        matched = matched[: cfg.limit]

    return matched


def run(
    *,
    dry_run: bool = False,
    query: ReposQuery | None = None,
) -> TaskResult:
    """Fetch, filter, and display GitHub repositories in a Rich table."""
    username = get_username()
    cfg = apply_overrides(load_repos_config(), query)
    repos = fetch_user_repositories(username)
    filtered = filter_repositories(repos, cfg)

    table = Table(
        title=f'{cfg.title} ({username}) — {len(filtered)}/{len(repos)}',
        box=box.ROUNDED,
        show_lines=cfg.show_lines,
        header_style='bold cyan',
    )
    for col in cfg.columns:
        table.add_column(
            col.header,
            style=col.style,
            justify=col.justify,  # type: ignore[arg-type]
            no_wrap=col.no_wrap,
        )

    for repo in filtered:
        table.add_row(*(format_cell(repo, col) for col in cfg.columns))

    Console().print(table)

    return build_task_result(
        task='repos',
        items_processed=len(filtered),
        targets_updated=[],
        dry_run=dry_run,
        details={
            'username': username,
            'total_fetched': len(repos),
            'matched_count': len(filtered),
            'sort_by': cfg.sort_by,
        },
    )
