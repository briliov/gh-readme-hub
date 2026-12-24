"""Synchronization task for tech stack SVG badges across repositories."""

from __future__ import annotations

import logging
import shutil
import urllib.parse
from collections import Counter, defaultdict
from typing import Any

import yaml
from badges.providers import build_pipeline, resolve_icon_info
from badges.svg_builder import create_svg_badge

from core.constants import (
    BADGES_DIR,
    GITHUB_WEB_URL,
    RAW_GITHUB_URL,
    STACK_CONFIG_PATH,
    STACK_END_MARKER,
    STACK_START_MARKER,
)
from core.utils.github import (
    collect_topics_data,
    fetch_brand_colors,
    get_username,
    update_remote_repo_readme,
)
from core.utils.reporter import (
    TaskResult,
    build_task_result,
    print_stack_report,
)

logger = logging.getLogger(__name__)

UNSORTED_GROUP_NAME: str = 'Unsorted'


def load_stack_config() -> tuple[
    set[str], dict[str, str], dict[str, list[str]],
]:
    """Load ignore list, label aliases, and topic groups from stack.yml."""
    if not STACK_CONFIG_PATH.is_file():
        return set(), {}, {}
    raw = yaml.safe_load(STACK_CONFIG_PATH.read_text(encoding='utf-8')) or {}
    ignore = {str(t).lower() for t in raw.get('ignore', [])}
    aliases = {
        str(k).lower(): str(v) for k, v in (raw.get('aliases') or {}).items()
    }
    groups = {
        str(g): [str(t).lower() for t in (items or [])]
        for g, items in (raw.get('groups') or {}).items()
    }
    return ignore, aliases, groups


def format_stack_yaml(payload: dict[str, Any]) -> str:
    """Render stack.yml with blank lines between sections, groups, and repos."""
    lines: list[str] = []

    # 1. ignore
    lines.append('ignore:')
    for item in payload.get('ignore') or []:
        lines.append(f'  - {item}')

    # 2. aliases
    lines.extend(['', 'aliases:'])
    aliases = payload.get('aliases') or {}
    if aliases:
        for key, val in aliases.items():
            lines.append(f'  {key}: {val}')
    else:
        lines.append('  {}')

    # 3. groups
    lines.extend(['', 'groups:'])
    for idx, (grp, items) in enumerate((payload.get('groups') or {}).items()):
        if idx > 0:
            lines.append('')
        lines.append(f'  {grp}:')
        if items:
            for item in items:
                lines.append(f'    - {item}')
        else:
            lines.append('    []')

    # 4. unresolved (missing icons grouped by repository URL)
    lines.extend(['', 'unresolved:'])
    unresolved = payload.get('unresolved') or {}
    if unresolved:
        for idx, (repo_url, topics) in enumerate(unresolved.items()):
            if idx > 0:
                lines.append('')
            lines.append(f'  {repo_url}:')
            for topic in topics:
                lines.append(f'    - {topic}')
    else:
        lines.append('  {}')

    # 5. unlinked_repos (owned repos missing TECH_STACK anchor markers)
    lines.extend(['', 'unlinked_repos:'])
    unlinked = payload.get('unlinked_repos') or {}
    if unlinked:
        for idx, (repo_url, topics) in enumerate(unlinked.items()):
            if idx > 0:
                lines.append('')
            lines.append(f'  {repo_url}:')
            if topics:
                for topic in topics:
                    lines.append(f'    - {topic}')
            else:
                lines.append('    []')
    else:
        lines.append('  {}')

    return chr(10).join(lines) + chr(10)


def sync_stack_config(
    username: str,
    ignore: set[str],
    aliases: dict[str, str],
    groups: dict[str, list[str]],
    valid_topics: dict[str, str],
    missing_icons: dict[str, list[str]],
    unlinked_repos: dict[str, list[str]],
) -> list[str]:
    """Persist Unsorted group, unresolved topics, and unlinked repos to stack.yml."""
    categorized: set[str] = set()
    updated_groups: dict[str, list[str]] = {}

    for grp, items in groups.items():
        if grp == UNSORTED_GROUP_NAME:
            continue
        updated_groups[grp] = list(items)
        categorized.update(items)

    unsorted_topics = sorted(
        topic for topic in valid_topics if topic not in categorized
    )
    updated_groups[UNSORTED_GROUP_NAME] = unsorted_topics

    repo_to_missing: dict[str, list[str]] = defaultdict(list)
    for topic, repos in missing_icons.items():
        for repo in repos:
            repo_to_missing[repo].append(topic)

    unresolved_by_url = {
        f'{GITHUB_WEB_URL}/{username}/{repo}': sorted(topics)
        for repo, topics in sorted(repo_to_missing.items())
    }

    unlinked_by_url = {
        f'{GITHUB_WEB_URL}/{username}/{repo}': sorted(topics)
        for repo, topics in sorted(unlinked_repos.items())
        if topics
    }

    payload: dict[str, Any] = {
        'ignore': sorted(ignore),
        'aliases': dict(sorted(aliases.items())),
        'groups': updated_groups,
        'unresolved': unresolved_by_url,
        'unlinked_repos': unlinked_by_url,
    }

    STACK_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    STACK_CONFIG_PATH.write_text(format_stack_yaml(payload), encoding='utf-8')
    logger.info(
        'Updated %s (unsorted=%d, unresolved_repos=%d, unlinked_repos=%d).',
        STACK_CONFIG_PATH.name,
        len(unsorted_topics),
        len(unresolved_by_url),
        len(unlinked_by_url),
    )
    return unsorted_topics


def format_grouped_html(
    topics: list[str],
    valid_topics: dict[str, str],
    username: str,
    groups: dict[str, list[str]],
    base_asset_prefix: str,
    *,
    heading: str | None = None,
    layout: str = 'table',
    collapsible: bool = False,
    is_open: bool = False,
) -> str:
    """Format HTML tech stack block honoring anchor attributes."""
    rendered_items: dict[str, str] = {}

    for topic in topics:
        low_topic = topic.lower()
        if low_topic not in valid_topics:
            continue
        label = valid_topics[low_topic]
        img_url = f'{base_asset_prefix}assets/badges/{topic}.svg'
        filter_url = (
            f'{GITHUB_WEB_URL}/{username}'
            f'?tab=repositories&topic={urllib.parse.quote(topic)}'
        )
        rendered_items[low_topic] = (
            f'<a href="{filter_url}">'
            f'<img src="{img_url}" alt="{label}" vspace="4" hspace="3"></a>'
        )

    grouped_blocks: dict[str, list[str]] = defaultdict(list)
    for grp, ordered_topics in groups.items():
        if grp == UNSORTED_GROUP_NAME:
            continue
        for t in ordered_topics:
            if t in rendered_items:
                grouped_blocks[grp].append(rendered_items.pop(t))

    ordered_groups = [g for g in groups if g != UNSORTED_GROUP_NAME]

    if layout == 'inline':
        flat_badges: list[str] = []
        for grp in ordered_groups:
            flat_badges.extend(grouped_blocks.get(grp) or [])
        if not flat_badges:
            return ''
        badges_str = chr(10).join(f'  {item}' for item in flat_badges)
        body = f'<p>{chr(10)}{badges_str}{chr(10)}</p>'
    else:
        rows: list[str] = []
        for grp in ordered_groups:
            items = grouped_blocks.get(grp)
            if not items:
                continue
            badges_line = chr(10).join(f'      {item}' for item in items)
            rows.append(
                f'  <tr>{chr(10)}'
                f'    <td width="220"><b>{grp}</b></td>{chr(10)}'
                f'    <td>{chr(10)}{badges_line}{chr(10)}    </td>{chr(10)}'
                f'  </tr>',
            )
        if not rows:
            return ''
        body = f'<table>{chr(10)}' + chr(10).join(rows) + f'{chr(10)}</table>'

    if collapsible:
        summary_title = heading or 'Tech Stack'
        open_attr = ' open' if is_open else ''
        return (
            f'<details{open_attr}>{chr(10)}'
            f'  <summary><b>{summary_title}</b></summary>{chr(10)}'
            f'  <br>{chr(10)}'
            f'{body}{chr(10)}'
            f'</details>'
        )

    if heading:
        return f'<h2>{heading}</h2>{chr(10)}{body}'
    return body


def run(*, dry_run: bool = False) -> TaskResult:
    """Generate SVG badges, audit anchors, sync stack.yml, and update READMEs."""
    username = get_username()
    brand_colors = fetch_brand_colors()
    topic_repos, repo_topics = collect_topics_data(username)

    if not dry_run:
        if BADGES_DIR.exists():
            shutil.rmtree(BADGES_DIR)
        BADGES_DIR.mkdir(parents=True, exist_ok=True)

    ignore, aliases, groups = load_stack_config()
    pipeline = build_pipeline()

    valid_topics: dict[str, str] = {}
    matched_records: list[dict[str, Any]] = []
    missing_icons: dict[str, list[str]] = {}
    ignored_count = 0
    total = len(topic_repos)

    for idx, (topic, repos) in enumerate(topic_repos.items(), start=1):
        low_topic = topic.lower()
        if low_topic in ignore:
            ignored_count += 1
            logger.info('[%d/%d] %-22s -> IGNORED', idx, total, topic)
            continue

        icon_res = resolve_icon_info(topic, brand_colors, pipeline)
        if not icon_res:
            missing_icons[topic] = repos
            logger.warning('[%d/%d] %-22s -> SKIPPED', idx, total, topic)
            continue

        label = aliases.get(low_topic, topic.replace('-', ' ')).upper()
        if not dry_run:
            create_svg_badge(
                topic, icon_res.data_uri, icon_res.color, display_label=label,
            )
        valid_topics[low_topic] = label

        logger.info(
            '[%d/%d] %-22s -> OK | %s', idx, total, topic, icon_res.provider,
        )
        matched_records.append(
            {
                'topic': topic,
                'provider': icon_res.provider,
                'source': icon_res.source_file,
                'color': icon_res.color,
                'count': len(repos),
            },
        )

    print_stack_report(username, matched_records, missing_icons)

    updated_targets: list[str] = []
    unlinked_repos: dict[str, list[str]] = {}
    raw_base = f'{RAW_GITHUB_URL}/{username}/gh-readme-hub/master/'

    profile_status = update_remote_repo_readme(
        username,
        username,
        lambda opts: format_grouped_html(
            list(topic_repos.keys()),
            valid_topics,
            username,
            groups,
            base_asset_prefix=raw_base,
            heading=opts.get('heading'),
            layout=opts.get('layout', 'table'),
            collapsible=opts.get('collapsible', '').lower() in ('true', '1', 'yes'),
            is_open=opts.get('open', '').lower() in ('true', '1', 'yes'),
        ),
        STACK_START_MARKER,
        STACK_END_MARKER,
        dry_run=dry_run,
    )
    if profile_status == 'updated':
        updated_targets.append(f'{username}/README.md')

    for repo_name, topics in repo_topics.items():
        if repo_name == 'gh-readme-hub':
            continue
        status = update_remote_repo_readme(
            username,
            repo_name,
            lambda opts, t=topics: format_grouped_html(
                t,
                valid_topics,
                username,
                groups,
                base_asset_prefix=raw_base,
                heading=opts.get('heading'),
                layout=opts.get('layout', 'table'),
                collapsible=opts.get('collapsible', '').lower() in ('true', '1', 'yes'),
                is_open=opts.get('open', '').lower() in ('true', '1', 'yes'),
            ),
            STACK_START_MARKER,
            STACK_END_MARKER,
            dry_run=dry_run,
        )
        if profile_status == 'updated':
            updated_targets.append(f'{username}/README.md')

    for repo_name, topics in repo_topics.items():
        if repo_name == 'gh-readme-hub':
            continue
        repo_html = format_grouped_html(
            topics,
            valid_topics,
            username,
            groups,
            base_asset_prefix=raw_base,
        )
        status = update_remote_repo_readme(
            username,
            repo_name,
            repo_html,
            STACK_START_MARKER,
            STACK_END_MARKER,
            dry_run=dry_run,
        )
        if status == 'updated':
            updated_targets.append(repo_name)
        elif status == 'missing_anchor':
            unlinked_repos[repo_name] = topics

    if dry_run:
        categorized = {
            t
            for g, items in groups.items()
            if g != UNSORTED_GROUP_NAME
            for t in items
        }
        unsorted_topics = sorted(
            t for t in valid_topics if t not in categorized
        )
    else:
        unsorted_topics = sync_stack_config(
            username,
            ignore,
            aliases,
            groups,
            valid_topics,
            missing_icons,
            unlinked_repos,
        )
        updated_targets.insert(0, f'configs/{STACK_CONFIG_PATH.name}')

    provider_counts = dict(Counter(r['provider'] for r in matched_records))
    return build_task_result(
        'stack',
        items_processed=total,
        targets_updated=updated_targets,
        dry_run=dry_run,
        details={
            'badges_generated': len(valid_topics),
            'ignored_count': ignored_count,
            'unsorted_topics': unsorted_topics,
            'missing_icons': sorted(missing_icons.keys()),
            'unlinked_repos': sorted(unlinked_repos.keys()),
            'providers': provider_counts,
        },
    )
