import argparse
from html import escape
import json
import os
from pathlib import Path
import sys
from typing import Any
import urllib.request

DEFAULT_CONFIG_PATH = Path(__file__).with_name('config.json')
API_ENDPOINT = 'https://api.github.com/users/{username}/repos?type=owner&per_page=100'


def fetch_public_repos(
    username: str,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch public owner repositories from GitHub REST API."""
    url = API_ENDPOINT.format(username=username)
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'gh-readme-hub-projects-builder',
    }
    auth_token = token or os.getenv('GITHUB_TOKEN') or os.getenv('GH_TOKEN')
    if auth_token:
        headers['Authorization'] = f'Bearer {auth_token}'

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = response.read().decode('utf-8')
    return json.loads(payload)


def _extract_status_and_stack(
    topics: list[str],
    status_cfg: dict[str, Any],
    ignore_topics: set[str],
) -> tuple[str, list[str]]:
    """Split repository topics into a status label and clean tech stack."""
    prefix = status_cfg.get('prefix', 'status-')
    default_status = status_cfg.get('default', 'Active')
    labels = status_cfg.get('labels', {})

    status = default_status
    stack: list[str] = []

    for topic in topics:
        normalized = topic.strip().lower()
        if not normalized or normalized in ignore_topics:
            continue
        if normalized.startswith(prefix):
            raw_key = normalized.removeprefix(prefix)
            status = labels.get(raw_key, raw_key.capitalize())
        else:
            stack.append(topic.strip())

    return status, stack


def _filter_and_sort_repos(
    repos: list[dict[str, Any]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter public owner repositories by marker topic and sort them."""
    source_cfg = config.get('source', {})
    include_forks = source_cfg.get('include_forks', False)
    filter_topic = config.get('filter_topic', 'showcase').lower()
    exclude_repos = {name.lower() for name in config.get('exclude_repos', [])}
    sort_by = config.get('sort_by', 'updated')
    max_items = config.get('max_items', 6)

    filtered: list[dict[str, Any]] = []
    for repo in repos:
        if repo.get('private', False):
            continue
        if not include_forks and repo.get('fork', False):
            continue
        if repo.get('name', '').lower() in exclude_repos:
            continue

        topics = [t.lower() for t in repo.get('topics', [])]
        if filter_topic and filter_topic not in topics:
            continue

        filtered.append(repo)

    sort_key_map = {
        'updated': lambda r: r.get('updated_at', ''),
        'pushed': lambda r: r.get('pushed_at', ''),
        'stargazers_count': lambda r: r.get('stargazers_count', 0),
        'name': lambda r: r.get('name', '').lower(),
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map['updated'])
    reverse = sort_by != 'name'

    filtered.sort(key=key_fn, reverse=reverse)
    return filtered[:max_items]


def build_projects_table(
    config: dict[str, Any] | None = None,
    repos: list[dict[str, Any]] | None = None,
    token: str | None = None,
) -> str:
    """Build a complete HTML table for personal showcase projects."""
    if config is None:
        config = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding='utf-8'))

    if repos is None:
        username = config.get('source', {}).get('username', 'briliov')
        repos = fetch_public_repos(username=username, token=token)

    selected_repos = _filter_and_sort_repos(repos, config)
    if not selected_repos:
        return '<p><i>No showcase projects found.</i></p>'

    status_cfg = config.get('status', {})
    ignore_topics = {
        t.lower() for t in config.get('ignore_topics', ['showcase'])
    }
    ignore_topics.add(config.get('filter_topic', 'showcase').lower())

    rows: list[str] = []
    for repo in selected_repos:
        name = escape(repo.get('name', 'unnamed'))
        url = escape(repo.get('html_url', '#'))
        raw_desc = repo.get('description') or 'No description provided.'
        desc = escape(raw_desc)

        status, stack = _extract_status_and_stack(
            repo.get('topics', []),
            status_cfg,
            ignore_topics,
        )
        stack_html = (
            f' (<code>{escape(", ".join(stack))}</code>)' if stack else ''
        )

        rows.append(
            '    <tr>\n'
            f'      <td><b><a href="{url}">{name}</a></b></td>\n'
            f'      <td>{desc}{stack_html}</td>\n'
            f'      <td><code>{escape(status)}</code></td>\n'
            '    </tr>',
        )

    rows_block = '\n'.join(rows)
    return (
        '<table>\n'
        '  <thead>\n'
        '    <tr>\n'
        '      <th align="left">Project</th>\n'
        '      <th align="left">Architecture &amp; Scope</th>\n'
        '      <th align="left">Status</th>\n'
        '    </tr>\n'
        '  </thead>\n'
        '  <tbody>\n'
        f'{rows_block}\n'
        '  </tbody>\n'
        '</table>'
    )


def main() -> None:
    """Run standalone CLI execution using local or custom JSON config."""
    parser = argparse.ArgumentParser(
        description='Build HTML showcase projects table.',
    )
    parser.add_argument(
        '--config',
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help='Path to JSON configuration file.',
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding='utf-8'))
    sys.stdout.write(f'{build_projects_table(config=config)}\n')


if __name__ == '__main__':
    main()
