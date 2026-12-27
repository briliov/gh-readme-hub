"""Synchronization task for hierarchical YAML-driven project showcases."""

from __future__ import annotations

import html
import logging
import urllib.parse
from collections import Counter
from typing import Any

import yaml
from projects.build import collect_projects

from core.constants import (
    BADGES_DIR,
    GITHUB_WEB_URL,
    PROJECTS_CONFIG_PATH,
    PROJECTS_END_MARKER,
    PROJECTS_START_MARKER,
    RAW_GITHUB_URL,
    TOKEN,
)
from core.utils.github import (
    get_username,
    sync_remote_repo_files,
    update_remote_repo_readme,
)
from core.utils.reporter import TaskResult, build_task_result

logger = logging.getLogger(__name__)

_COLUMN_HEADERS: dict[str, tuple[str, str]] = {
    'project': ('Project', 'left'),
    'description': ('Description', 'left'),
    'stack': ('Stack', 'left'),
    'status': ('Status', 'center'),
    'stars': ('Stars', 'center'),
}

_DEFAULT_STATUSES: dict[str, str] = {
    'active': 'Active',
    'wip': 'In Progress',
}


def load_projects_config() -> dict[str, Any]:
    """Load hierarchical project showcase rules from configs/projects.yml."""
    if not PROJECTS_CONFIG_PATH.is_file():
        return {'tags': {}}
    return yaml.safe_load(PROJECTS_CONFIG_PATH.read_text(encoding='utf-8')) or {
        'tags': {},
    }


def _as_list(val: Any) -> list[str]:
    """Normalize a string or list into a clean list of strings."""
    if not val:
        return []
    if isinstance(val, str):
        return [val]
    return [str(x) for x in val]


def _fetch_all_repos(
    username: str,
    status_labels: dict[str, str],
) -> list[dict[str, Any]]:
    """Fetch all non-fork owned repositories and filter statuses to allowed map."""
    cfg = {
        'source': {
            'username': username,
            'include_forks': False,
            'exclude_profile_repo': True,
        },
        'queries': [
            {
                'id': 'all',
                'filter': {'mode': 'any'},
                'sort': 'pushed',
                'limit': 200,
            },
        ],
        'parsing': {
            'status_prefix': 'status-',
            'default_status': '',
            'status_labels': status_labels,
            'ignore_topics': [
                'portfolio',
                'personal',
                'community',
                'practice',
            ],
        },
    }
    res = collect_projects(config=cfg, token=TOKEN)
    repos = list((res.get('queries') or {}).get('all') or [])
    allowed_values = set(status_labels.values())
    for repo in repos:
        raw_status = str(repo.get('status') or '')
        repo['status'] = raw_status if raw_status in allowed_values else ''
    return repos


def _matches_node(repo: dict[str, Any], node: dict[str, Any]) -> bool:
    """Return True if a repository satisfies node prefix/topics/exclude rules."""
    name = str(repo.get('name') or '')
    low_name = name.lower()

    excludes = {x.lower() for x in _as_list(node.get('exclude'))}
    if low_name in excludes:
        return False

    if node.get('other'):
        return True

    prefixes = [p.lower() for p in _as_list(node.get('prefix'))]
    topics_wanted = {t.lower() for t in _as_list(node.get('topics'))}

    if not prefixes and not topics_wanted:
        return True

    repo_topics = {str(t).lower() for t in (repo.get('stack') or [])}
    repo_topics.add(str(repo.get('status') or '').lower())

    prefix_hit = any(low_name.startswith(p) for p in prefixes)
    topic_hit = bool(topics_wanted & repo_topics)
    return prefix_hit or topic_hit


def filter_repos_for_node(
    repos: list[dict[str, Any]],
    node: dict[str, Any],
    default_limit: int = 20,
) -> list[dict[str, Any]]:
    """Filter and slice repositories matching a single config node."""
    limit = int(node.get('limit', default_limit))
    matched = [r for r in repos if _matches_node(r, node)]
    return matched[:limit]


def _extract_key_stack(
    repos: list[dict[str, Any]],
    node: dict[str, Any],
    *,
    auto_key_stack: bool = False,
    top_n: int = 3,
) -> list[str]:
    """Return explicit key_stack from node (or auto-pick only when enabled)."""
    manual = [t.lower() for t in _as_list(node.get('key_stack'))]
    if manual:
        return [t for t in manual if (BADGES_DIR / f'{t}.svg').is_file()]

    if not auto_key_stack:
        return []

    counts: Counter[str] = Counter()
    for repo in repos:
        seen_in_repo: set[str] = set()
        for raw_topic in repo.get('stack') or []:
            low = str(raw_topic).lower()
            if low not in seen_in_repo and (BADGES_DIR / f'{low}.svg').is_file():
                counts[low] += 1
                seen_in_repo.add(low)

    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [topic for topic, _ in ranked[:top_n]]


def _render_stack_cell(
    stack_topics: list[str],
    username: str,
    base_asset_prefix: str,
) -> str:
    """Render SVG badges only for topics that have a generated badge file."""
    parts: list[str] = []
    for topic in stack_topics:
        low = topic.lower()
        if (BADGES_DIR / f'{low}.svg').is_file():
            filter_url = (
                f'{GITHUB_WEB_URL}/{username}'
                f'?tab=repositories&topic={urllib.parse.quote(low)}'
            )
            img_url = f'{base_asset_prefix}assets/badges/{low}.svg'
            parts.append(
                f'<a href="{filter_url}">'
                f'<img src="{img_url}" alt="{html.escape(low.upper())}" '
                f'height="22" vspace="2" hspace="2"></a>',
            )
    return '\n      '.join(parts) if parts else '—'


def render_projects_table(
    projects: list[dict[str, Any]],
    columns: list[str],
    username: str,
    base_asset_prefix: str,
) -> str:
    """Render a leaf HTML table of repositories without emojis."""
    if not projects:
        return ''

    valid_cols = [c for c in columns if c in _COLUMN_HEADERS]
    if not valid_cols:
        return ''

    header_cells = [
        f'      <th align="{_COLUMN_HEADERS[c][1]}">{_COLUMN_HEADERS[c][0]}</th>'
        for c in valid_cols
    ]
    rows: list[str] = [
        '  <thead>',
        '    <tr>',
        *header_cells,
        '    </tr>',
        '  </thead>',
        '  <tbody>',
    ]

    for proj in projects:
        name = html.escape(str(proj.get('name', '')))
        repo_url = html.escape(str(proj.get('url') or proj.get('html_url') or ''))
        homepage = proj.get('homepage')
        desc = html.escape(
            str(proj.get('description') or 'No description provided.'),
        )
        status = str(proj.get('status') or '').strip()
        stars = int(proj.get('stars') or 0)

        rows.append('    <tr>')
        for col in valid_cols:
            if col == 'project':
                title = f'<a href="{repo_url}">{name}</a>'
                if homepage:
                    safe_home = html.escape(str(homepage))
                    title += f'<br><sub><a href="{safe_home}">Live Demo</a></sub>'
                rows.append(f'      <td>{title}</td>')
            elif col == 'description':
                rows.append(f'      <td>{desc}</td>')
            elif col == 'stack':
                stack_html = _render_stack_cell(
                    list(proj.get('stack') or []),
                    username,
                    base_asset_prefix,
                )
                rows.append(f'      <td>\n      {stack_html}\n      </td>')
            elif col == 'status':
                cell_val = html.escape(status) if status else '—'
                rows.append(f'      <td align="center">{cell_val}</td>')
            elif col == 'stars':
                rows.append(f'      <td align="center">{stars}</td>')
        rows.append('    </tr>')

    rows.append('  </tbody>')
    return '<table>\n' + '\n'.join(rows) + '\n</table>'


def render_directory_table(
    entries: list[dict[str, Any]],
    username: str,
    base_asset_prefix: str,
) -> str:
    """Render a summary index table with Category [N], Description, and Key Stack."""
    if not entries:
        return ''

    has_key_stack = any(bool(entry.get('key_stack')) for entry in entries)
    headers = [
        '      <th align="left" width="240">Category</th>',
        '      <th align="left">Description</th>',
    ]
    if has_key_stack:
        headers.append('      <th align="left">Key Stack</th>')

    rows: list[str] = [
        '  <thead>',
        '    <tr>',
        *headers,
        '    </tr>',
        '  </thead>',
        '  <tbody>',
    ]
    for entry in entries:
        title = html.escape(entry['title'])
        url = html.escape(entry['url'])
        desc = html.escape(entry['desc'] or '—')
        count = int(entry['count'])
        count_label = f'{count} project{"s" if count != 1 else ""}'
        rows.extend(
            [
                '    <tr>',
                f'      <td><a href="{url}">{title}</a> '
                f'<sub>[{count_label}]</sub></td>',
                f'      <td>{desc}</td>',
            ]
        )
        if has_key_stack:
            stack_html = _render_stack_cell(
                list(entry.get('key_stack') or []),
                username,
                base_asset_prefix,
            )
            rows.append(f'      <td>\n      {stack_html}\n      </td>')
        rows.append('    </tr>')
    rows.append('  </tbody>')
    return '<table>\n' + '\n'.join(rows) + '\n</table>'


def _build_breadcrumbs(
    slug_path: list[str],
    titles_by_path: dict[tuple[str, ...], str],
) -> str:
    """Render relative breadcrumb trail `Profile / Projects / ...`."""
    depth = len(slug_path) + 1
    up_to_root = '../' * depth
    up_to_projects = '../' * len(slug_path)

    crumbs = [
        f'[Profile]({up_to_root}README.md)',
        f'[Projects]({up_to_projects}README.md)',
    ]
    for idx in range(1, len(slug_path)):
        prefix = tuple(slug_path[:idx])
        label = titles_by_path.get(prefix, prefix[-1].replace('-', ' ').title())
        rel_up = '../' * (len(slug_path) - idx)
        crumbs.append(f'[{label}]({rel_up}README.md)')

    current_label = titles_by_path.get(
        tuple(slug_path),
        slug_path[-1].replace('-', ' ').title(),
    )
    crumbs.append(f'**{current_label}**')
    return ' / '.join(crumbs)


def _format_page_document(
    breadcrumbs: str,
    title: str,
    desc: str,
    body_html: str,
) -> str:
    """Format a generated page with `## About` and `## Projects` sections."""
    lines = [breadcrumbs, '', f'# {title}', '']
    if desc:
        lines.extend(['## About', '', desc, ''])
    lines.extend(['## Projects', '', body_html, ''])
    return '\n'.join(lines)


def _register_node_page(
    slug_path: list[str],
    title: str,
    desc: str,
    body_html: str,
    *,
    titles_by_path: dict[tuple[str, ...], str],
    remote_files: dict[str, str],
) -> None:
    """Register relative path `projects/<slug_path>/README.md` with About/Projects."""
    rel_path = f'projects/{"/".join(slug_path)}/README.md'
    breadcrumbs = _build_breadcrumbs(slug_path, titles_by_path)
    remote_files[rel_path] = _format_page_document(
        breadcrumbs,
        title,
        desc,
        body_html,
    )


def build_node_tree(
    slug_path: list[str],
    node: dict[str, Any],
    candidate_repos: list[dict[str, Any]],
    *,
    inherited_cols: list[str],
    inherited_limit: int,
    auto_key_stack: bool = False,
    titles_by_path: dict[tuple[str, ...], str],
    username: str,
    raw_base: str,
    remote_files: dict[str, str],
) -> tuple[str, list[dict[str, Any]]]:
    """Recursively render a node and return `(html_block, matched_repos)`."""
    cols = list(node.get('columns') or inherited_cols)
    limit = int(node.get('limit', inherited_limit))
    title = str(node.get('title') or slug_path[-1].replace('-', ' ').title())
    desc = str(node.get('desc') or '').strip()
    titles_by_path[tuple(slug_path)] = title

    scoped_repos = filter_repos_for_node(candidate_repos, node, default_limit=200)
    groups: dict[str, Any] = node.get('groups') or {}

    if not groups:
        leaf_repos = scoped_repos[:limit]
        table_html = render_projects_table(leaf_repos, cols, username, raw_base)
        if not table_html:
            return '', []
        _register_node_page(
            slug_path,
            title,
            desc,
            table_html,
            titles_by_path=titles_by_path,
            remote_files=remote_files,
        )
        return table_html, leaf_repos

    regular_keys = [k for k, v in groups.items() if not (v or {}).get('other')]
    other_keys = [k for k, v in groups.items() if (v or {}).get('other')]
    ordered_keys = [*regular_keys, *other_keys]

    remaining = list(scoped_repos)
    page_entries: list[dict[str, Any]] = []
    anchor_entries: list[dict[str, Any]] = []
    collected_repos: list[dict[str, Any]] = []

    for child_slug in ordered_keys:
        child_node = dict(groups[child_slug] or {})
        child_path = [*slug_path, child_slug]
        child_title = str(
            child_node.get('title') or child_slug.replace('-', ' ').title(),
        )
        child_desc = str(child_node.get('desc') or '').strip()

        if child_node.get('other'):
            matched_for_child = list(remaining)
        else:
            matched_for_child = [r for r in remaining if _matches_node(r, child_node)]
            matched_names = {r['name'] for r in matched_for_child}
            remaining = [r for r in remaining if r['name'] not in matched_names]

        child_body, child_repos = build_node_tree(
            child_path,
            child_node,
            matched_for_child,
            inherited_cols=cols,
            inherited_limit=limit,
            auto_key_stack=auto_key_stack,
            titles_by_path=titles_by_path,
            username=username,
            raw_base=raw_base,
            remote_files=remote_files,
        )
        if not child_body or not child_repos:
            continue

        key_stack = _extract_key_stack(
            child_repos,
            child_node,
            auto_key_stack=auto_key_stack,
        )
        page_entries.append(
            {
                'title': child_title,
                'url': f'{child_slug}/README.md',
                'desc': child_desc,
                'count': len(child_repos),
                'key_stack': key_stack,
            }
        )
        anchor_entries.append(
            {
                'title': child_title,
                'url': f'projects/{"/".join(child_path)}/README.md',
                'desc': child_desc,
                'count': len(child_repos),
                'key_stack': key_stack,
            }
        )
        collected_repos.extend(child_repos)

    page_dir_html = render_directory_table(page_entries, username, raw_base)
    if not page_dir_html:
        return '', []

    _register_node_page(
        slug_path,
        title,
        desc,
        page_dir_html,
        titles_by_path=titles_by_path,
        remote_files=remote_files,
    )

    if node.get('expand'):
        anchor_dir_html = render_directory_table(anchor_entries, username, raw_base)
        return anchor_dir_html, collected_repos

    self_entry = [
        {
            'title': title,
            'url': f'projects/{"/".join(slug_path)}/README.md',
            'desc': desc,
            'count': len(collected_repos),
            'key_stack': _extract_key_stack(
                collected_repos,
                node,
                auto_key_stack=auto_key_stack,
            ),
        },
    ]
    return render_directory_table(self_entry, username, raw_base), collected_repos


def run(*, dry_run: bool = False, **_kwargs: Any) -> TaskResult:
    """Build project tables and emit nested README pages inside target repo."""
    username = get_username()
    raw_cfg = load_projects_config()
    root_title = str(raw_cfg.get('title') or 'Projects Showcase')
    root_desc = str(raw_cfg.get('desc') or '').strip()
    default_cols = list(
        raw_cfg.get('columns') or ['project', 'description', 'stack', 'status'],
    )
    default_limit = int(raw_cfg.get('limit', 12))
    auto_key_stack = bool(raw_cfg.get('auto_key_stack', False))
    status_labels = {
        str(k).lower(): str(v)
        for k, v in (raw_cfg.get('statuses') or _DEFAULT_STATUSES).items()
    }
    tags_map: dict[str, Any] = raw_cfg.get('tags') or {}

    all_repos = _fetch_all_repos(username, status_labels)
    raw_base = f'{RAW_GITHUB_URL}/{username}/gh-readme-hub/master/'

    rendered_by_tag: dict[str, str] = {}
    remote_files: dict[str, str] = {}
    titles_by_path: dict[tuple[str, ...], str] = {}
    root_entries: list[dict[str, Any]] = []
    total_matched = 0

    for tag, raw_node in tags_map.items():
        node = dict(raw_node or {})
        html_block, matched_repos = build_node_tree(
            [tag],
            node,
            all_repos,
            inherited_cols=default_cols,
            inherited_limit=default_limit,
            auto_key_stack=auto_key_stack,
            titles_by_path=titles_by_path,
            username=username,
            raw_base=raw_base,
            remote_files=remote_files,
        )
        rendered_by_tag[tag] = html_block
        if html_block and matched_repos:
            total_matched += len(matched_repos)
            root_entries.append(
                {
                    'title': titles_by_path[(tag,)],
                    'url': f'{tag}/README.md',
                    'desc': str(node.get('desc') or '').strip(),
                    'count': len(matched_repos),
                    'key_stack': _extract_key_stack(
                        matched_repos,
                        node,
                        auto_key_stack=auto_key_stack,
                    ),
                }
            )

    if root_entries:
        root_table = render_directory_table(root_entries, username, raw_base)
        remote_files['projects/README.md'] = _format_page_document(
            '[Profile](../README.md) / **Projects**',
            root_title,
            root_desc,
            root_table,
        )

    updated_targets: list[str] = []
    status = update_remote_repo_readme(
        username,
        username,
        lambda attrs: rendered_by_tag.get((attrs.get('tag') or '').strip(), ''),
        PROJECTS_START_MARKER,
        PROJECTS_END_MARKER,
        dry_run=dry_run,
        multi=True,
    )
    if status == 'updated':
        updated_targets.append(f'{username}/README.md')

    if status != 'missing_anchor' and remote_files:
        synced_paths = sync_remote_repo_files(
            username,
            username,
            remote_files,
            prefix_dir='projects',
            dry_run=dry_run,
        )
        updated_targets.extend(synced_paths)

    return build_task_result(
        'projects',
        items_processed=total_matched,
        targets_updated=updated_targets,
        dry_run=dry_run,
        details={
            'remote_pages': sorted(remote_files.keys()),
        },
    )
