#!/usr/bin/env python3
"""Pure data aggregator for public GitHub repositories."""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().with_name('config.json')
REPO_ROOT = Path(__file__).resolve().parents[2]
USER_CONFIG_PATH = REPO_ROOT / 'projects_config.json'
API_ENDPOINT = 'https://api.github.com/users/{username}/repos?type=owner&per_page=100'


def resolve_username(config_username: str | None = None) -> str:
    """Resolve target GitHub username from config, CI env, git remote, or git user."""
    if config_username:
        return config_username.strip()

    env_owner = os.getenv('GITHUB_REPOSITORY_OWNER') or os.getenv('GH_USER')
    if env_owner:
        return env_owner.strip()

    try:
        remote_res = subprocess.run(
            ['git', 'remote', 'get-url', 'origin'],
            capture_output=True,
            text=True,
            check=False,
        )
        remote_url = remote_res.stdout.strip()
        match = re.search(r'github\.com[:/]([^/]+)/', remote_url)
        if match:
            return match.group(1)

        user_res = subprocess.run(
            ['git', 'config', '--get', 'user.name'],
            capture_output=True,
            text=True,
            check=False,
        )
        git_user = user_res.stdout.strip()
        if git_user and ' ' not in git_user:
            return git_user
    except OSError:
        pass

    sys.exit(
        'Error: Target GitHub username is required. '
        'Pass -u <username> or set it in config.',
    )


def load_merged_config(explicit_path: Path | None = None) -> dict[str, Any]:
    """Load default config and merge user overrides if available."""
    base_cfg = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding='utf-8'))

    override_path: Path | None = None
    if explicit_path is not None:
        if not explicit_path.is_file():
            sys.exit(f'Error: Config file not found: {explicit_path}')
        override_path = explicit_path
    elif USER_CONFIG_PATH.is_file():
        override_path = USER_CONFIG_PATH

    if override_path is not None and override_path != DEFAULT_CONFIG_PATH:
        user_cfg = json.loads(override_path.read_text(encoding='utf-8'))
        for key in ('source', 'parsing'):
            if key in user_cfg and isinstance(user_cfg[key], dict):
                base_cfg.setdefault(key, {}).update(user_cfg[key])
        if 'queries' in user_cfg and isinstance(user_cfg['queries'], list):
            base_cfg['queries'] = user_cfg['queries']

    return base_cfg


def fetch_public_repos(
    username: str,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch raw public owner repositories from GitHub REST API."""
    url = API_ENDPOINT.format(username=username)
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'github-projects-aggregator',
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
    parsing_cfg: dict[str, Any],
    ignore_patterns: list[re.Pattern[str]],
) -> tuple[str, list[str]]:
    """Split repository topics into a status label and clean tech stack."""
    prefix = parsing_cfg.get('status_prefix', 'status-')
    default_status = parsing_cfg.get('default_status', 'Active')
    labels = parsing_cfg.get('status_labels', {})

    status = default_status
    stack: list[str] = []

    for topic in topics:
        clean_topic = topic.strip()
        normalized = clean_topic.lower()
        if not normalized:
            continue
        if any(pat.search(normalized) for pat in ignore_patterns):
            continue
        if normalized.startswith(prefix):
            raw_key = normalized.removeprefix(prefix)
            status = labels.get(raw_key, raw_key.capitalize())
        else:
            stack.append(clean_topic)

    return status, stack


def _matches_repo(
    repo_name: str,
    topics: list[str],
    name_regex: re.Pattern[str] | None,
    topic_regex: re.Pattern[str] | None,
    mode: str,
) -> bool:
    """Evaluate whether repository matches name and/or topic regex patterns."""
    if name_regex is None and topic_regex is None:
        return True

    checks: list[bool] = []
    if name_regex is not None:
        checks.append(bool(name_regex.search(repo_name)))
    if topic_regex is not None:
        checks.append(any(bool(topic_regex.search(t)) for t in topics))

    return all(checks) if mode == 'all' else any(checks)


def _filter_and_sort(
    repos: list[dict[str, Any]],
    source_cfg: dict[str, Any],
    query_cfg: dict[str, Any],
    username: str,
) -> list[dict[str, Any]]:
    """Filter and sort repositories for a single query specification."""
    include_forks = source_cfg.get('include_forks', False)
    exclude_profile = source_cfg.get('exclude_profile_repo', True)

    filter_cfg = query_cfg.get('filter', {})
    mode = filter_cfg.get('mode', 'any').lower()
    raw_name_pat = filter_cfg.get('name_pattern')
    raw_topic_pat = filter_cfg.get('topic_pattern')
    exclude_repos = {name.lower() for name in filter_cfg.get('exclude', [])}
    if exclude_profile:
        exclude_repos.add(username.lower())

    name_regex = re.compile(raw_name_pat, re.IGNORECASE) if raw_name_pat else None
    topic_regex = re.compile(raw_topic_pat, re.IGNORECASE) if raw_topic_pat else None

    sort_by = query_cfg.get('sort', 'updated')
    limit = query_cfg.get('limit', 6)

    filtered: list[dict[str, Any]] = []
    for repo in repos:
        if repo.get('private', False):
            continue
        if not include_forks and repo.get('fork', False):
            continue

        repo_name = repo.get('name', '')
        if repo_name.lower() in exclude_repos:
            continue

        topics = [t.lower() for t in repo.get('topics', [])]
        if not _matches_repo(repo_name, topics, name_regex, topic_regex, mode):
            continue

        filtered.append(repo)

    sort_key_map = {
        'updated': lambda r: r.get('updated_at', ''),
        'pushed': lambda r: r.get('pushed_at', ''),
        'stars': lambda r: r.get('stargazers_count', 0),
        'name': lambda r: r.get('name', '').lower(),
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map['updated'])
    filtered.sort(key=key_fn, reverse=(sort_by != 'name'))
    return filtered[:limit]


def normalize_repo(
    repo: dict[str, Any],
    parsing_cfg: dict[str, Any],
    ignore_patterns: list[re.Pattern[str]],
) -> dict[str, Any]:
    """Transform raw GitHub API repository payload into clean structured record."""
    status, stack = _extract_status_and_stack(
        repo.get('topics', []),
        parsing_cfg,
        ignore_patterns,
    )
    return {
        'name': repo.get('name', 'unnamed'),
        'url': repo.get('html_url', ''),
        'homepage': repo.get('homepage') or None,
        'description': repo.get('description') or None,
        'stack': stack,
        'status': status,
        'language': repo.get('language') or None,
        'stars': repo.get('stargazers_count', 0),
        'updated_at': repo.get('updated_at'),
        'pushed_at': repo.get('pushed_at'),
    }


def collect_projects(
    config: dict[str, Any] | None = None,
    repos: list[dict[str, Any]] | None = None,
    token: str | None = None,
) -> dict[str, Any]:
    """Collect and normalize repository selections defined in config queries."""
    if config is None:
        config = load_merged_config()

    source_cfg = config.get('source', {})
    username = resolve_username(source_cfg.get('username'))
    if repos is None:
        repos = fetch_public_repos(username=username, token=token)

    parsing_cfg = config.get('parsing', {})
    queries_cfg = config.get('queries', [])

    results: dict[str, list[dict[str, Any]]] = {}
    for query_spec in queries_cfg:
        query_id = query_spec.get('id', 'projects')
        matched_repos = _filter_and_sort(repos, source_cfg, query_spec, username)

        raw_ignores = list(parsing_cfg.get('ignore_topics', []))
        topic_pat = query_spec.get('filter', {}).get('topic_pattern')
        if topic_pat:
            raw_ignores.append(topic_pat)
        ignore_patterns = [re.compile(pat, re.IGNORECASE) for pat in raw_ignores if pat]

        results[query_id] = [
            normalize_repo(repo, parsing_cfg, ignore_patterns) for repo in matched_repos
        ]

    return {
        'username': username,
        'queries': results,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for data aggregation."""
    parser = argparse.ArgumentParser(
        description='Aggregate and normalize public GitHub repositories as JSON.',
    )
    parser.add_argument('-c', '--config', type=Path, help='Path to custom JSON config.')
    parser.add_argument('-u', '--user', help='Target GitHub username.')
    parser.add_argument(
        '-n',
        '--name-pattern',
        help='Regex pattern for repository name.',
    )
    parser.add_argument(
        '-t',
        '--topic-pattern',
        help='Regex pattern for repository topics.',
    )
    parser.add_argument(
        '--match-mode',
        choices=['any', 'all'],
        help='Filter combination mode.',
    )
    parser.add_argument('-s', '--sort', choices=['updated', 'pushed', 'stars', 'name'])
    parser.add_argument('-m', '--max', type=int, help='Max items per query.')
    parser.add_argument('-o', '--out', type=Path, help='Output JSON file path.')
    return parser.parse_args(argv)


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    config = load_merged_config(args.config)

    if args.user:
        config.setdefault('source', {})['username'] = args.user

    for query_spec in config.get('queries', []):
        flt = query_spec.setdefault('filter', {})
        if args.name_pattern is not None:
            flt['name_pattern'] = args.name_pattern or None
        if args.topic_pattern is not None:
            flt['topic_pattern'] = args.topic_pattern or None
        if args.match_mode:
            flt['mode'] = args.match_mode
        if args.sort:
            query_spec['sort'] = args.sort
        if args.max is not None:
            query_spec['limit'] = args.max

    payload = collect_projects(config=config)
    rendered_json = json.dumps(payload, indent=2, ensure_ascii=False)

    if args.out is not None:
        target = args.out.expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f'{rendered_json}\n', encoding='utf-8')
        sys.stdout.write(f'Saved JSON data -> {target}\n')
        return

    sys.stdout.write(f'{rendered_json}\n')


if __name__ == '__main__':
    main()
