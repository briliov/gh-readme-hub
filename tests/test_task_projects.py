"""Pytest suite for hierarchical YAML-driven project showcase synchronization."""

from __future__ import annotations

from pathlib import Path

import pytest

import core  # noqa: F401
from core.tasks import TASKS, projects
from core.utils import github as gh_utils
from core.utils import injector


def test_projects_registered_in_tasks() -> None:
    """Verify projects task is registered in global TASKS registry."""
    assert 'projects' in TASKS
    assert TASKS['projects'] is projects.run


def test_hierarchical_tree_emits_relative_files_for_target_repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify nested project README pages use relative links inside target repo."""
    badges_dir = tmp_path / 'assets' / 'badges'
    badges_dir.mkdir(parents=True)
    (badges_dir / 'python.svg').write_text('<svg/>', encoding='utf-8')
    (badges_dir / 'django.svg').write_text('<svg/>', encoding='utf-8')

    cfg_file = tmp_path / 'projects.yml'
    cfg_file.write_text(
        'title: Projects Showcase\n'
        'desc: All projects\n'
        'tags:\n'
        '  personal:\n'
        '    title: Personal Projects\n'
        '    desc: Pet apps\n'
        '    topics: [personal]\n'
        '  practice:\n'
        '    title: Practice Projects\n'
        '    desc: Educational repos\n'
        '    prefix: [practicum-]\n'
        '    groups:\n'
        '      django:\n'
        '        title: Django & DRF\n'
        '        desc: Django web apps\n'
        '        prefix: [practicum-django-]\n'
        '      other:\n'
        '        title: Other Practice\n'
        '        desc: Scripts\n'
        '        other: true\n',
        encoding='utf-8',
    )

    monkeypatch.setattr(projects, 'BADGES_DIR', badges_dir)
    monkeypatch.setattr(projects, 'PROJECTS_CONFIG_PATH', cfg_file)
    monkeypatch.setattr(projects, 'get_username', lambda: 'briliov')
    monkeypatch.setattr(
        projects,
        '_fetch_all_repos',
        lambda *_: [
            {
                'name': 'my-bot',
                'url': 'https://github.com',
                'description': 'Telegram bot',
                'stack': ['python', 'personal'],
                'status': 'Active',
            },
            {
                'name': 'practicum-django-foodgram',
                'url': 'https://github.com',
                'description': 'Foodgram platform',
                'stack': ['python', 'django', 'cli'],
                'status': 'Active',
            },
            {
                'name': 'practicum-parser-pep',
                'url': 'https://github.com',
                'description': 'PEP parser',
                'stack': ['python', 'scraping'],
                'status': 'Active',
            },
        ],
    )
    monkeypatch.setattr(
        projects,
        'update_remote_repo_readme',
        lambda *a, **kw: 'updated',
    )

    captured_files: dict[str, str] = {}

    def _fake_sync(
        user: str,
        repo: str,
        files: dict[str, str],
        prefix_dir: str = 'projects',
        *,
        dry_run: bool = False,
    ) -> list[str]:
        captured_files.update(files)
        return [f'{repo}/{k}' for k in files]

    monkeypatch.setattr(projects, 'sync_remote_repo_files', _fake_sync)

    res = projects.run(dry_run=False)
    assert res.status == 'updated'
    assert res.items_processed == 3

    assert 'projects/README.md' in captured_files
    root_text = captured_files['projects/README.md']
    assert '[Profile](../README.md) / **Projects**' in root_text
    assert 'Personal Projects</a> <sub>[1 project]</sub>' in root_text
    assert '## About' in root_text
    assert '## Projects' in root_text

    django_text = captured_files['projects/practice/django/README.md']
    assert '[Profile](../../../README.md) / [Projects](../../README.md)' in django_text
    assert '<a href="https://github.com">practicum-django-foodgram</a>' in django_text
    assert '<code>cli</code>' not in django_text


def test_multi_anchor_injection_with_compact_tags() -> None:
    """Verify multiple PROJECTS anchors render independently."""
    readme = (
        '<!-- PROJECTS:START tag="personal" -->\n<!-- PROJECTS:END -->\n'
        '<!-- PROJECTS:START tag="practice" -->\n<!-- PROJECTS:END -->\n'
    )
    rendered = {
        'personal': '<table>personal</table>',
        'practice': '<table>practice</table>',
    }
    updated = injector.inject_all_blocks(
        readme,
        'PROJECTS',
        lambda attrs: rendered.get(attrs.get('tag', ''), ''),
    )
    assert '<table>personal</table>' in updated
    assert '<table>practice</table>' in updated

def test_sync_remote_repo_files_dry_run_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify atomic Git Trees sync detects creations, updates, and deletions."""
    same_sha = gh_utils._git_blob_sha(b'same content')
    old_sha = gh_utils._git_blob_sha(b'old content')

    def _fake_github_request(url: str, **_: object) -> dict[str, object]:
        if url.endswith('/repos/briliov/briliov'):
            return {'default_branch': 'main'}
        if url.endswith('/git/ref/heads/main'):
            return {'object': {'sha': 'commit_head_sha'}}
        if url.endswith('/git/commits/commit_head_sha'):
            return {'tree': {'sha': 'base_tree_sha'}}
        if url.endswith('/git/trees/base_tree_sha?recursive=1'):
            return {
                'tree': [
                    {'type': 'blob', 'path': 'projects/same.md', 'sha': same_sha},
                    {'type': 'blob', 'path': 'projects/changed.md', 'sha': old_sha},
                    {'type': 'blob', 'path': 'projects/obsolete.md', 'sha': 'deadbeef'},
                ],
            }
        return {}

    monkeypatch.setattr(gh_utils, 'github_request', _fake_github_request)

    desired = {
        'projects/same.md': 'same content',
        'projects/changed.md': 'new content',
        'projects/added.md': 'brand new',
    }
    changed = gh_utils.sync_remote_repo_files(
        'briliov', 'briliov', desired, prefix_dir='projects', dry_run=True,
    )
    assert changed == [
        'briliov/projects/obsolete.md',
        'briliov/projects/added.md',
        'briliov/projects/changed.md',
    ]
