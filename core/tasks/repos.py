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

DEFAULT_EMPTY_CELL: str = "[dim]—[/dim]"
REQUIRED_COL_KEYS: tuple[str, ...] = ("id", "field", "header")
VALID_JUSTIFY: tuple[str, ...] = ("left", "center", "right")
VALID_COL_TYPES: tuple[str, ...] = (
    "text",
    "number",
    "date",
    "list",
    "bool",
    "size_kb",
    "repo_type",
)


class ReposConfigError(ValueError):
    """Raised when configs/repos.yml has invalid or incomplete schema."""


@dataclass
class ColumnDef:
    """Strict declarative column schema parsed from configs/repos.yml."""

    id: str
    field: str
    header: str
    col_type: str = "text"
    style: str = "white"
    justify: str = "left"
    no_wrap: bool = False
    empty: str = DEFAULT_EMPTY_CELL
    separator: str = ", "
    width: int | None = None
    max_width: int | None = None
    ratio: int | None = None
    overflow: str = "fold"
    link_field: str | None = None


@dataclass
class ReposQuery:
    """Runtime filter and display overrides passed via CLI."""

    include: list[str] | None = None
    exclude: list[str] | None = None
    repo_types: list[str] | None = None
    languages: list[str] | None = None
    topics: list[str] | None = None
    sort_by: str | None = None
    descending: bool | None = None
    limit: int | None = None
    columns: list[str] | None = None
    no_filters: bool = False


@dataclass
class ReposConfig:
    """Normalized configuration loaded from configs/repos.yml."""

    title: str = "GitHub Repositories Overview"
    columns: list[ColumnDef] = field(default_factory=list)
    sort_by: str = "stargazers_count"
    descending: bool = True
    show_lines: bool = True
    expand: bool = True
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    repo_types: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    limit: int | None = None


def parse_column(raw_col: Any, index: int) -> ColumnDef:
    """Validate required fields, types, and choices for a YAML column."""
    if not isinstance(raw_col, dict):
        raise ReposConfigError(
            f"display.columns[{index}] must be a mapping, "
            f"got {type(raw_col).__name__}.",
        )

    missing = [key for key in REQUIRED_COL_KEYS if not raw_col.get(key)]
    if missing:
        raise ReposConfigError(
            f"display.columns[{index}] missing required keys: "
            f"{', '.join(missing)}.",
        )

    col_id = str(raw_col["id"]).strip()
    col_type = str(raw_col.get("type") or "text").strip()
    if col_type not in VALID_COL_TYPES:
        raise ReposConfigError(
            f"Column '{col_id}' has unsupported type '{col_type}'.",
        )

    justify = str(raw_col.get("justify") or "left").strip()
    if justify not in VALID_JUSTIFY:
        raise ReposConfigError(
            f"Column '{col_id}' has invalid justify '{justify}'.",
        )

    return ColumnDef(
        id=col_id,
        field=str(raw_col["field"]).strip(),
        header=str(raw_col["header"]).strip(),
        col_type=col_type,
        style=str(raw_col.get("style") or "white"),
        justify=justify,
        no_wrap=bool(raw_col.get("no_wrap", False)),
        empty=str(raw_col.get("empty") or DEFAULT_EMPTY_CELL),
        separator=str(raw_col.get("separator") or ", "),
        width=raw_col.get("width"),
        max_width=raw_col.get("max_width"),
        ratio=raw_col.get("ratio"),
        overflow=str(raw_col.get("overflow") or "fold"),
        link_field=raw_col.get("link_field"),
    )


def load_repos_config() -> ReposConfig:
    """Load and validate display schema and filter rules from repos.yml."""
    if not REPOS_CONFIG_PATH.is_file():
        raise ReposConfigError(f"Config file not found: {REPOS_CONFIG_PATH}")

    try:
        raw = yaml.safe_load(REPOS_CONFIG_PATH.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ReposConfigError(f"Failed to parse YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise ReposConfigError("repos.yml must be a YAML mapping.")

    disp = raw.get("display")
    if not isinstance(disp, dict):
        raise ReposConfigError("Missing or invalid 'display' section.")

    raw_cols = disp.get("columns")
    if not isinstance(raw_cols, list) or not raw_cols:
        raise ReposConfigError("'display.columns' must be a non-empty list.")

    columns = [parse_column(item, idx) for idx, item in enumerate(raw_cols)]
    seen_ids: set[str] = set()
    for col in columns:
        if col.id in seen_ids:
            raise ReposConfigError(f"Duplicate column id '{col.id}'.")
        seen_ids.add(col.id)

    flt = raw.get("filters") or {}
    if not isinstance(flt, dict):
        raise ReposConfigError("'filters' section must be a YAML mapping.")

    return ReposConfig(
        title=str(disp.get("title") or "GitHub Repositories Overview"),
        columns=columns,
        sort_by=str(disp.get("sort_by") or "stargazers_count"),
        descending=bool(disp.get("descending", True)),
        show_lines=bool(disp.get("show_lines", True)),
        expand=bool(disp.get("expand", True)),
        include=[str(x).lower() for x in (flt.get("include") or [])],
        exclude=[str(x).lower() for x in (flt.get("exclude") or [])],
        repo_types=[str(x).lower() for x in (flt.get("types") or [])],
        languages=[str(x).lower() for x in (flt.get("languages") or [])],
        topics=[str(x).lower() for x in (flt.get("topics") or [])],
        limit=flt.get("limit"),
    )


def apply_overrides(cfg: ReposConfig, query: ReposQuery | None) -> ReposConfig:
    """Merge runtime CLI overrides into loaded YAML configuration."""
    if query is None:
        return cfg

    list_fields = ("include", "exclude", "repo_types", "languages", "topics")
    if query.no_filters:
        for attr in list_fields:
            setattr(cfg, attr, [])
        cfg.limit = None

    for attr in list_fields:
        val = getattr(query, attr)
        if val is not None:
            setattr(cfg, attr, [item.lower() for item in val])

    for attr in ("sort_by", "limit"):
        val = getattr(query, attr)
        if val is not None:
            setattr(cfg, attr, val)

    if query.columns is not None:
        existing = {col.id: col for col in cfg.columns}
        cfg.columns = [
            existing.get(col_id)
            or ColumnDef(
                id=col_id,
                field=col_id,
                header=col_id.replace("_", " ").title(),
            )
            for col_id in query.columns
        ]

    return cfg


def resolve_field(data: dict[str, Any], path: str) -> Any:
    """Resolve top-level or dot-separated nested keys in repository dict."""
    current: Any = data
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def get_repo_types(repo: dict[str, Any]) -> set[str]:
    """Return normalized GitHub type tags matching GitHub UI filters."""
    tags: set[str] = {"all"}
    tags.add("private" if repo.get("private") else "public")
    tags.add("forks" if repo.get("fork") else "sources")
    if repo.get("archived"):
        tags.add("archived")
    if repo.get("is_template"):
        tags.add("templates")
    if repo.get("mirror_url"):
        tags.add("mirrors")
    return tags


def format_repo_type(repo: dict[str, Any]) -> str:
    """Build human-readable repository type label from API flags."""
    tags: list[str] = [
        "[red]Private[/red]"
        if repo.get("private")
        else "[green]Public[/green]",
    ]
    tags.append(
        "[yellow]Fork[/yellow]" if repo.get("fork") else "[blue]Source[/blue]",
    )
    if repo.get("archived"):
        tags.append("[dim]Archived[/dim]")
    if repo.get("is_template"):
        tags.append("[magenta]Template[/magenta]")
    if repo.get("mirror_url"):
        tags.append("[cyan]Mirror[/cyan]")
    return " · ".join(tags)


def format_cell(repo: dict[str, Any], col: ColumnDef) -> str:
    """Format a repository field according to its declarative ColumnDef."""
    if col.col_type == "repo_type":
        return format_repo_type(repo)

    val = resolve_field(repo, col.field)
    if val is None or val == "" or val == []:
        return col.empty

    if col.col_type == "list" and isinstance(val, list):
        items = [str(item) for item in val if item is not None]
        rendered = col.separator.join(items) if items else ""
    elif col.col_type == "date":
        rendered = str(val)[:10]
    elif col.col_type == "bool":
        rendered = "Yes" if bool(val) else "No"
    elif col.col_type == "size_kb":
        kb = int(val)
        rendered = f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb} KB"
    else:
        rendered = str(val).strip()

    if not rendered:
        return col.empty
    if col.link_field:
        url = resolve_field(repo, col.link_field)
        if url:
            return f"[link={url}]{rendered}[/link]"
    return rendered


def filter_repositories(
    repos: list[dict[str, Any]],
    cfg: ReposConfig,
) -> list[dict[str, Any]]:
    """Filter and sort repository items according to active config."""
    matched: list[dict[str, Any]] = []
    for repo in repos:
        if cfg.repo_types and not (get_repo_types(repo) & set(cfg.repo_types)):
            continue

        name = str(repo.get("name", "")).lower()
        lang = str(repo.get("language") or "").lower()
        topics = [str(t).lower() for t in (repo.get("topics") or [])]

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
            return (1, "")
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
    repos = fetch_user_repositories(username, include_all=True)
    filtered = filter_repositories(repos, cfg)

    table = Table(
        title=f"{cfg.title} ({username}) — {len(filtered)}/{len(repos)}",
        box=box.ROUNDED,
        show_lines=cfg.show_lines,
        expand=cfg.expand,
        header_style="bold cyan",
    )
    for col in cfg.columns:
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

    for repo in filtered:
        table.add_row(*(format_cell(repo, col) for col in cfg.columns))

    Console().print(table)

    return build_task_result(
        task="repos",
        items_processed=len(filtered),
        targets_updated=[],
        dry_run=dry_run,
        details={
            "username": username,
            "total_fetched": len(repos),
            "matched_count": len(filtered),
            "sort_by": cfg.sort_by,
        },
    )
