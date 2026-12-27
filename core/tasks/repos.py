"""Repository audit task with YAML config and CLI filtering."""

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

DEFAULT_COLUMNS: list[str] = [
    'name',
    'description',
    'language',
    'topics',
    'stars',
    'updated',
]

COLUMN_SPECS: dict[str, tuple[str, str, str, bool]] = {
    'name': ('Repository', 'bold green', 'left', True),
    'description': ('Description', 'white', 'left', False),
    'language': ('Language', 'magenta', 'center', True),
    'topics': ('Topics', 'cyan', 'left', False),
    'stars': ('Stars', 'yellow', 'right', True),
    'updated': ('Updated', 'dim', 'center', True),
    'url': ('URL', 'blue', 'left', False),
}


@dataclass
class ReposQuery:
    """Runtime filter and display overrides for repository inspection."""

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
    columns: list[str] = field(default_factory=lambda: list(DEFAULT_COLUMNS))
    sort_by: str = 'stars'
    descending: bool = True
    show_lines: bool = True
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    include_archived: bool = False
    limit: int | None = None


def load_repos_config() -> ReposConfig:
    """Load display and filter settings from configs/repos.yml."""
    if not REPOS_CONFIG_PATH.is_file():
        return ReposConfig()

    raw = yaml.safe_load(REPOS_CONFIG_PATH.read_text(encoding='utf-8')) or {}
    disp = raw.get('display') or {}
    flt = raw.get('filters') or {}

    return ReposConfig(
        title=str(disp.get('title') or 'GitHub Repositories Overview'),
        columns=list(disp.get('columns') or DEFAULT_COLUMNS),
        sort_by=str(disp.get('sort_by') or 'stars'),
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
    """Merge CLI overrides into loaded YAML configuration."""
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
    if query.columns is not None:
        cfg.columns = query.columns
    if query.include_archived is not None:
        cfg.include_archived = query.include_archived

    return cfg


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

    sort_keys: dict[str, Any] = {
        'stars': lambda r: (
            int(r.get('stargazers_count', 0)),
            str(r.get('updated_at', '')),
        ),
        'updated': lambda r: str(r.get('updated_at', '')),
        'name': lambda r: str(r.get('name', '')).lower(),
    }
    key_fn = sort_keys.get(cfg.sort_by, sort_keys['stars'])
    reverse = cfg.descending if cfg.sort_by != 'name' else False
    matched.sort(key=key_fn, reverse=reverse)

    if cfg.limit is not None and cfg.limit > 0:
        matched = matched[: cfg.limit]

    return matched


def format_cell(repo: dict[str, Any], col: str) -> str:
    """Format a single repository attribute for Rich table output."""
    if col == 'name':
        return str(repo.get('name', ''))
    if col == 'description':
        desc = str(repo.get('description') or '').strip()
        return desc or '[dim]— no description —[/dim]'
    if col == 'language':
        return str(repo.get('language') or '—')
    if col == 'topics':
        topics = repo.get('topics') or []
        return ', '.join(topics) if topics else '[dim]—[/dim]'
    if col == 'stars':
        return str(repo.get('stargazers_count', 0))
    if col == 'updated':
        raw_date = str(repo.get('updated_at') or '')
        return raw_date[:10] if raw_date else '—'
    if col == 'url':
        return str(repo.get('html_url') or '—')
    return str(repo.get(col, '—'))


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

    active_cols = [c for c in cfg.columns if c in COLUMN_SPECS]
    if not active_cols:
        active_cols = list(DEFAULT_COLUMNS)

    table = Table(
        title=f'{cfg.title} ({username}) — {len(filtered)}/{len(repos)}',
        box=box.ROUNDED,
        show_lines=cfg.show_lines,
        header_style='bold cyan',
    )
    for col in active_cols:
        header, style, justify, no_wrap = COLUMN_SPECS[col]
        table.add_column(
            header,
            style=style,
            justify=justify,  # type: ignore[arg-type]
            no_wrap=no_wrap,
        )

    for repo in filtered:
        table.add_row(*(format_cell(repo, col) for col in active_cols))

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
