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
        str(g): [str(t).lower() for t in items]
        for g, items in (raw.get('groups') or {}).items()
    }
    return ignore, aliases, groups

def format_grouped_html(
    topics: list[str],
    valid_topics: dict[str, str],
    username: str,
    groups: dict[str, list[str]],
    base_asset_prefix: str,
) -> str:
    """Format compact HTML badge links grouped by stack.yml categories."""
    fallback_group = (
        list(groups.keys())[-1] if groups else 'Tools & Ecosystem'
    )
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
        for t in ordered_topics:
            if t in rendered_items:
                grouped_blocks[grp].append(rendered_items.pop(t))

    for t in sorted(rendered_items.keys()):
        grouped_blocks[fallback_group].append(rendered_items[t])

    ordered_groups = list(groups.keys())
    if fallback_group not in ordered_groups:
        ordered_groups.append(fallback_group)

    rows: list[str] = []
    for grp in ordered_groups:
        items = grouped_blocks.get(grp)
        if not items:
            continue
        badges_line = '\n'.join(f'      {item}' for item in items)
        rows.append(
            f'  <tr>\n'
            f'    <td width="220"><b>{grp}</b></td>\n'
            f'    <td>\n{badges_line}\n    </td>\n'
            f'  </tr>',
        )

    if not rows:
        return ''

    return '<table>\n' + '\n'.join(rows) + '\n</table>'

def run(*, dry_run: bool = False) -> TaskResult:
    """Generate SVG badges and inject tech stack blocks into remote READMEs."""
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
    raw_base = f'{RAW_GITHUB_URL}/{username}/gh-readme-hub/master/'

    profile_html = format_grouped_html(
        list(topic_repos.keys()),
        valid_topics,
        username,
        groups,
        base_asset_prefix=raw_base,
    )
    if profile_html and update_remote_repo_readme(
        username,
        username,
        profile_html,
        STACK_START_MARKER,
        STACK_END_MARKER,
        dry_run=dry_run,
    ):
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
        if repo_html and update_remote_repo_readme(
            username,
            repo_name,
            repo_html,
            STACK_START_MARKER,
            STACK_END_MARKER,
            dry_run=dry_run,
        ):
            updated_targets.append(repo_name)

    provider_counts = dict(Counter(r['provider'] for r in matched_records))
    return build_task_result(
        'stack',
        items_processed=total,
        targets_updated=updated_targets,
        dry_run=dry_run,
        details={
            'badges_generated': len(valid_topics),
            'ignored_count': ignored_count,
            'missing_icons': sorted(missing_icons.keys()),
            'providers': provider_counts,
        },
    )
