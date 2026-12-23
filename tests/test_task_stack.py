"""Pytest suite for the tech stack synchronization task."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from badges.providers.base import IconResult

import core  # noqa: F401
from core.tasks import TASKS, stack


def test_stack_registered_in_tasks() -> None:
    """Verify stack task is registered in global TASKS registry."""
    assert 'stack' in TASKS
    assert TASKS['stack'] is stack.run

def test_format_grouped_html_orders_and_fallbacks() -> None:
    """Verify topics are placed into configured groups with fallback."""
    valid = {'python': 'PYTHON', 'docker': 'DOCKER', 'redis': 'REDIS'}
    groups = {'Languages': ['python'], 'Tools': []}
    html = stack.format_grouped_html(
        ['redis', 'python', 'docker'],
        valid,
        'briliov',
        groups,
        base_asset_prefix='./',
    )
    assert '<b>Languages</b>' in html
    assert '<table>' in html and '<b>Tools</b>' in html
    assert 'assets/badges/python.svg' in html
    assert 'assets/badges/docker.svg' in html
    assert 'assets/badges/redis.svg' in html

def test_stack_run_dry_run_and_write_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify stack.run handles ignore, aliases, missing icons, and dry_run."""
    fake_topic_repos = {
        'python': ['repo-a'],
        'showcase': ['repo-a'],
        'unknown-tech': ['repo-b'],
    }
    fake_repo_topics = {
        'repo-a': ['python', 'showcase'],
        'repo-b': ['unknown-tech'],
    }
    fake_icon = IconResult(
        provider='Devicon',
        data_uri='data:image/svg+xml;base64,PHN2Zy8+',
        color='#3776ab',
        source_file='python.svg',
    )

    def fake_resolve(
        topic: str, colors: dict[str, str], pipeline: list,
    ) -> IconResult | None:
        return fake_icon if topic == 'python' else None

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
        stack, 'collect_topics_data', lambda _: (fake_topic_repos, fake_repo_topics),
    )
    monkeypatch.setattr(stack, 'build_pipeline', list)
    monkeypatch.setattr(stack, 'resolve_icon_info', fake_resolve)
    monkeypatch.setattr(stack, 'create_svg_badge', mock_badge)
    monkeypatch.setattr(
        stack,
        'update_remote_repo_readme',
        lambda user, repo, *a, **kw: repo == user,
    )

    # 1. Dry-run mode
    dry_res = stack.run(dry_run=True)
    assert dry_res.status == 'dry_run'
    assert dry_res.items_processed == 3
    assert dry_res.targets_updated == ['briliov/README.md']
    assert dry_res.details['badges_generated'] == 1
    assert dry_res.details['ignored_count'] == 1
    assert dry_res.details['missing_icons'] == ['unknown-tech']
    mock_badge.assert_not_called()

    # 2. Real run mode
    real_res = stack.run(dry_run=False)
    assert real_res.status == 'updated'
    assert real_res.targets_updated == ['briliov/README.md']
    mock_badge.assert_called_once()
