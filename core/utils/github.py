"""Cached GitHub API client and repository synchronization utilities."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from core.constants import (
    DEVICON_META_URL,
    GITHUB_API_URL,
    RAW_GITHUB_URL,
    REPO_ROOT,
    TOKEN,
)
from core.report import log_detail, log_error, log_stage, log_warn
from core.utils.injector import (
    extract_anchor_options,
    inject_all_blocks,
    inject_block,
)

SIMPLE_ICONS_META_URLS: tuple[str, ...] = (
    f'{RAW_GITHUB_URL}/simple-icons/simple-icons/develop/data/simple-icons.json',
    f'{RAW_GITHUB_URL}/simple-icons/simple-icons/develop/_data/simple-icons.json',
)

_REPOS_CACHE: dict[str, list[dict[str, Any]]] = {}


def get_username() -> str:
    """Resolve target GitHub username from environment or git origin remote."""
    owner = os.getenv('GITHUB_REPOSITORY_OWNER')
    if owner:
        return owner

    try:
        remote_url = subprocess.check_output(
            ['git', 'config', '--get', 'remote.origin.url'],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        match = re.search(r'github\.com[:/]([^/]+)/', remote_url)
        if match:
            return match.group(1)
    except (OSError, subprocess.SubprocessError):
        pass

    return 'briliov'


def github_request(
    url: str,
    method: str = 'GET',
    payload: dict[str, Any] | None = None,
) -> Any:
    """Execute an HTTP request against GitHub API or raw content endpoints."""
    headers: dict[str, str] = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'gh-readme-hub',
    }
    if TOKEN:
        headers['Authorization'] = f'Bearer {TOKEN}'

    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    if data is not None:
        headers['Content-Type'] = 'application/json'

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode('utf-8', errors='replace')
        log_detail('GitHub HTTP %d on %s %s: %s', exc.code, method, url, err_body)
        if exc.code == 403 and method in ('PUT', 'POST', 'DELETE'):
            log_error(
                'HTTP 403 Forbidden on %s %s — check PAT_TOKEN secret permissions: %s',
                method,
                url,
                err_body,
            )
        raise


def fetch_user_repositories(
    username: str,
    *,
    include_all: bool = False,
) -> list[dict[str, Any]]:
    """Return cached list of repositories for the target user."""
    cache_key = f'{username}:all' if include_all else username
    if cache_key in _REPOS_CACHE:
        return _REPOS_CACHE[cache_key]

    log_stage('Fetching repositories for user: %s', username)
    all_repos: list[dict[str, Any]] = []
    page = 1
    while True:
        if include_all and TOKEN:
            endpoint = (
                f'{GITHUB_API_URL}/user/repos'
                f'?affiliation=owner&per_page=100&page={page}'
            )
        else:
            endpoint = (
                f'{GITHUB_API_URL}/users/{username}/repos'
                f'?type=owner&per_page=100&page={page}'
            )
        batch = github_request(endpoint)
        if not isinstance(batch, list) or not batch:
            break
        all_repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    if include_all:
        _REPOS_CACHE[cache_key] = all_repos
        return all_repos

    filtered: list[dict[str, Any]] = [
        repo
        for repo in all_repos
        if not repo.get('fork') and repo.get('name') != username
    ]
    _REPOS_CACHE[cache_key] = filtered
    return filtered


def fetch_brand_colors() -> dict[str, str]:
    """Fetch brand hex colors from Simple Icons and Devicon metadata."""
    colors: dict[str, str] = {}
    for meta_url in SIMPLE_ICONS_META_URLS:
        try:
            si_data = github_request(meta_url)
            icons_list = (
                si_data.get('icons', []) if isinstance(si_data, dict) else si_data
            )
            if isinstance(icons_list, list) and icons_list:
                for item in icons_list:
                    slug = re.sub(
                        r'[^a-z0-9]',
                        '',
                        item.get('title', '').lower(),
                    )
                    hex_color = item.get('hex', '').lstrip('#')
                    if slug and len(hex_color) == 6:
                        colors[slug] = f'#{hex_color}'
                break
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            log_detail('Simple Icons fetch failed for %s: %s', meta_url, exc)

    try:
        dev_data = github_request(DEVICON_META_URL)
        if isinstance(dev_data, list):
            for item in dev_data:
                name = item.get('name', '')
                hex_color = item.get('color', '').lstrip('#')
                if name and len(hex_color) == 6:
                    colors[name] = f'#{hex_color}'
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        log_warn('Could not fetch devicon.json colors: %s', exc)

    return colors


def collect_topics_data(
    username: str,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Aggregate topic_repos and repo_topics maps from cached repositories."""
    repos = fetch_user_repositories(username)
    topic_repos: dict[str, list[str]] = defaultdict(list)
    repo_topics: dict[str, list[str]] = {}

    for repo in repos:
        repo_name = str(repo.get('name', ''))
        topics = [str(t) for t in repo.get('topics', [])]
        repo_topics[repo_name] = topics
        for topic in topics:
            topic_repos[topic].append(repo_name)

    sorted_topics = dict(
        sorted(topic_repos.items(), key=lambda item: (-len(item[1]), item[0])),
    )
    log_stage(
        'Collected %d unique topics across %d repos.',
        len(sorted_topics),
        len(repo_topics),
    )
    return sorted_topics, repo_topics


def update_remote_repo_readme(
    username: str,
    repo_name: str,
    new_block: str | Callable[[dict[str, str]], str],
    start_marker: str,
    end_marker: str,
    *,
    dry_run: bool = False,
    multi: bool = False,
) -> str:
    """Inject updated block into a remote repository README via Contents API."""
    api_url = f'{GITHUB_API_URL}/repos/{username}/{repo_name}/contents/README.md'
    try:
        file_info = github_request(api_url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            log_detail('No README.md in %s (HTTP 404), skipping.', repo_name)
            return 'missing_anchor'
        raise

    raw_b64 = file_info.get('content', '')
    current_text = base64.b64decode(raw_b64).decode('utf-8')

    anchor_name = (
        start_marker.removeprefix('<!--')
        .removesuffix('-->')
        .strip()
        .removesuffix(':START')
        .strip()
    )
    try:
        if callable(new_block) and multi:
            updated_text = inject_all_blocks(current_text, anchor_name, new_block)
        elif callable(new_block):
            options = extract_anchor_options(current_text, anchor_name)
            if options is None:
                return 'missing_anchor'
            updated_text = inject_block(
                current_text,
                new_block(options),
                start_marker,
                end_marker,
            )
        else:
            updated_text = inject_block(
                current_text,
                new_block,
                start_marker,
                end_marker,
            )
    except ValueError:
        return 'missing_anchor'

    if updated_text == current_text:
        return 'unchanged'

    if dry_run:
        log_stage('[DRY-RUN] Would update %s/README.md', repo_name)
        return 'updated'

    payload = {
        'message': 'DOCS | Update repository README section',
        'content': base64.b64encode(updated_text.encode('utf-8')).decode('ascii'),
        'sha': file_info['sha'],
    }
    github_request(api_url, method='PUT', payload=payload)
    log_stage('Updated %s/README.md', repo_name)
    return 'updated'



def _git_blob_sha(content_bytes: bytes) -> str:
    """Compute exact Git blob SHA-1 digest for UTF-8 file bytes."""
    header = f'blob {len(content_bytes)}\0'.encode()
    return hashlib.sha1(header + content_bytes).hexdigest()


def sync_remote_repo_files(
    username: str,
    repo_name: str,
    desired_files: dict[str, str],
    prefix_dir: str = 'projects',
    *,
    dry_run: bool = False,
) -> list[str]:
    """Atomically create, update, or prune files under `prefix_dir` in one commit."""
    repo_info = github_request(f'{GITHUB_API_URL}/repos/{username}/{repo_name}')
    branch = str(repo_info.get('default_branch') or 'main')

    ref_data = github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/ref/heads/{branch}',
    )
    head_commit_sha = str(ref_data['object']['sha'])
    commit_data = github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/commits/{head_commit_sha}',
    )
    base_tree_sha = str(commit_data['tree']['sha'])

    tree_data = github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/trees/{base_tree_sha}?recursive=1',
    )
    existing_shas: dict[str, str] = {}
    for item in tree_data.get('tree') or []:
        path = str(item.get('path') or '')
        if item.get('type') == 'blob' and path.startswith(f'{prefix_dir}/'):
            existing_shas[path] = str(item.get('sha') or '')

    changed_paths: list[str] = []
    tree_entries: list[dict[str, Any]] = []

    for old_path in sorted(existing_shas):
        if old_path not in desired_files:
            if dry_run:
                log_stage('[DRY-RUN] Would delete %s/%s', repo_name, old_path)
                changed_paths.append(f'{repo_name}/{old_path}')
                continue
            file_info = github_request(
                f'{GITHUB_API_URL}/repos/{username}/{repo_name}/contents/{old_path}',
            )
            github_request(
                f'{GITHUB_API_URL}/repos/{username}/{repo_name}/contents/{old_path}',
                method='DELETE',
                payload={
                    'message': f'DOCS | Remove obsolete {old_path}',
                    'sha': file_info['sha'],
                },
            )
            log_stage('Deleted %s/%s', repo_name, old_path)
            changed_paths.append(f'{repo_name}/{old_path}')
            tree_entries.append({
                'path': old_path,
                'mode': '100644',
                'type': 'blob',
                'sha': None,
            })

    for rel_path, content in sorted(desired_files.items()):
        raw_bytes = content.encode('utf-8')
        new_sha = _git_blob_sha(raw_bytes)
        if existing_shas.get(rel_path) == new_sha:
            continue

        if dry_run:
            log_stage('[DRY-RUN] Would write %s/%s', repo_name, rel_path)
            changed_paths.append(f'{repo_name}/{rel_path}')
            continue

        payload: dict[str, Any] = {
            'message': f'DOCS | Update {rel_path}',
            'content': base64.b64encode(content.encode('utf-8')).decode('ascii'),
        }
        if current_sha:
            payload['sha'] = current_sha
        github_request(api_url, method='PUT', payload=payload)
        log_stage('Updated %s/%s', repo_name, rel_path)
        changed_paths.append(f'{repo_name}/{rel_path}')
        tree_entries.append({
            'path': rel_path,
            'mode': '100644',
            'type': 'blob',
            'content': content,
        })

    if not tree_entries:
        return []

    if dry_run:
        for target in changed_paths:
            logger.info('[DRY-RUN] Would sync %s', target)
        return changed_paths

    new_tree = github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/trees',
        method='POST',
        payload={'base_tree': base_tree_sha, 'tree': tree_entries},
    )
    new_commit = github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/commits',
        method='POST',
        payload={
            'message': f'DOCS | Sync {prefix_dir}/ ({len(tree_entries)} files)',
            'tree': new_tree['sha'],
            'parents': [head_commit_sha],
        },
    )
    github_request(
        f'{GITHUB_API_URL}/repos/{username}/{repo_name}/git/refs/heads/{branch}',
        method='PATCH',
        payload={'sha': new_commit['sha']},
    )
    logger.info(
        'Atomically synced %d file(s) in %s/%s/ (1 commit)',
        len(tree_entries),
        username,
        repo_name,
    )
    return changed_paths
