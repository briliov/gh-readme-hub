"""Pytest suite for the tech stack synchronization task."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from badges.providers.base import IconResult

import core  # noqa: F401
from core.tasks import TASKS, stack


def test_stack_registered_in_tasks() -> None:
    """Verify stack task is registered in global TASKS registry."""
    assert 'stack' in TASKS
    assert TASKS['stack'] is stack.run


def test_format_grouped_html_skips_unsorted_group() -> None:
    """Verify only explicit groups render in HTML while Unsorted is omitted."""
    valid = {'python': 'PYTHON', 'docker': 'DOCKER', 'redis': 'REDIS'}
    groups = {'Languages': ['python'], 'Unsorted': []}
    html = stack.format_grouped_html(
        ['redis', 'python', 'docker'],
        valid,
        'briliov',
        groups,
        base_asset_prefix='./',
    )
    assert '<table>' in html
    assert '<b>Languages</b>' in html
    assert '<b>Unsorted</b>' not in html
    assert 'assets/badges/python.svg' in html
    assert 'assets/badges/docker.svg' not in html
    assert 'assets/badges/redis.svg' not in html


def test_stack_run_syncs_unsorted_and_unresolved_to_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify stack.run writes Unsorted and unresolved sections to stack.yml."""
    fake_topic_repos = {
        'python': ['repo-a'],
        'celery': ['repo-a'],
        'showcase': ['repo-a'],
        'unknown-tech': ['repo-b'],
    }
    fake_repo_topics = {
        'repo-a': ['python', 'celery', 'showcase'],
        'repo-b': ['unknown-tech'],
    }

    def fake_resolve(
        topic: str,
        colors: dict[str, str],
        pipeline: list,
    ) -> IconResult | None:
        if topic in ('python', 'celery'):
            return IconResult(
                provider='Devicon',
                data_uri='data:image/svg+xml;base64,PHN2Zy8+',
                source_file=f'{topic}.svg',
                color='#3776ab',
            )
        return None

    badges_dir = tmp_path / 'assets' / 'badges'
    stack_cfg = tmp_path / 'stack.yml'
    stack_cfg.write_text(
        'ignore:\n  - showcase\naliases:\n  python: Python 3\n'
        'groups:\n  Core:\n    - python\n',
        encoding='utf-8',
    )

    mock_badge = MagicMock()
    monkeypatch.setattr(stack, 'BADGES_DIR', badges_dir)
    monkeypatch.setattr(stack, 'STACK_CONFIG_PATH', stack_cfg)
    monkeypatch.setattr(stack, 'get_username', lambda: 'briliov')
    monkeypatch.setattr(stack, 'fetch_brand_colors', lambda: {'python': '#3776ab'})
    monkeypatch.setattr(
        stack,
        'collect_topics_data',
        lambda _: (fake_topic_repos, fake_repo_topics),
    )
    monkeypatch.setattr(stack, 'build_pipeline', list)
    monkeypatch.setattr(stack, 'resolve_icon_info', fake_resolve)
    monkeypatch.setattr(stack, 'create_svg_badge', mock_badge)
    monkeypatch.setattr(
        stack,
        'update_remote_repo_readme',
        lambda user, repo, *a, **kw: 'updated' if repo == user else 'missing_anchor',
    )

    # 1. Dry-run mode does not overwrite stack.yml
    dry_res = stack.run(dry_run=True)
    assert dry_res.status == 'dry_run'
    assert dry_res.details['unsorted_topics'] == ['celery']
    assert dry_res.details['missing_icons'] == ['unknown-tech']
    mock_badge.assert_not_called()
    assert 'unresolved' not in stack_cfg.read_text(encoding='utf-8')

    # 2. Live mode rewrites stack.yml with Unsorted and unresolved sections
    real_res = stack.run(dry_run=False)
    assert real_res.status == 'updated'
    assert 'configs/stack.yml' in real_res.targets_updated
    assert mock_badge.call_count == 2

    saved_cfg = yaml.safe_load(stack_cfg.read_text(encoding='utf-8'))
    assert saved_cfg['groups']['Core'] == ['python']
    assert saved_cfg['groups']['Unsorted'] == ['celery']
    expected_url = f'{stack.GITHUB_WEB_URL}/briliov/repo-b'
    assert saved_cfg['unresolved'] == {expected_url: ['unknown-tech']}
    assert saved_cfg['unlinked_repos'] == {
        f'{stack.GITHUB_WEB_URL}/briliov/repo-a': ['celery', 'python', 'showcase'],
        expected_url: ['unknown-tech'],
    }


def test_format_grouped_html_collapsible_spoiler() -> None:
    """Verify collapsible=True wraps content in <details> and hides when empty."""
    valid = {'python': 'PYTHON'}
    groups = {'Languages': ['python']}

    closed_html = stack.format_grouped_html(
        ['python'],
        valid,
        'briliov',
        groups,
        base_asset_prefix='./',
        heading='Tech Stack',
        layout='inline',
        collapsible=True,
    )
    assert closed_html.startswith('<details>\n  <summary><b>Tech Stack</b></summary>')
    assert closed_html.endswith('</details>')

    open_html = stack.format_grouped_html(
        ['python'],
        valid,
        'briliov',
        groups,
        base_asset_prefix='./',
        heading='Tech Stack',
        collapsible=True,
        is_open=True,
    )
    assert open_html.startswith('<details open>')

    empty_html = stack.format_grouped_html(
        ['unknown'],
        valid,
        'briliov',
        groups,
        base_asset_prefix='./',
        heading='Tech Stack',
        collapsible=True,
    )
    assert empty_html == ''
