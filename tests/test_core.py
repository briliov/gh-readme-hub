"""Pytest suite for core orchestration, utilities, and CLI dispatcher."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core import __main__ as cli_main
from core.utils import github, injector, reporter


def test_inject_block_replaces_content_between_markers() -> None:
    """Ensure content strictly between start and end markers is replaced."""
    source = 'Header\n<!-- TEST:START -->\nold\n<!-- TEST:END -->\nFooter'
    result = injector.inject_block(
        source,
        '<p>new</p>',
        '<!-- TEST:START -->',
        '<!-- TEST:END -->',
    )
    assert (
        result == 'Header\n<!-- TEST:START -->\n<p>new</p>\n<!-- TEST:END -->\nFooter'
    )


def test_inject_block_raises_when_markers_missing() -> None:
    """Ensure ValueError is raised when target markers do not exist."""
    with pytest.raises(ValueError, match='not found'):
        injector.inject_block(
            'Plain markdown without markers',
            '<p>new</p>',
            '<!-- MISSING:START -->',
            '<!-- MISSING:END -->',
        )


@pytest.mark.parametrize(
    ('targets', 'dry_run', 'skipped', 'expected'),
    [
        (['README.md'], False, True, 'skipped'),
        (['README.md'], True, False, 'dry_run'),
        (['README.md'], False, False, 'updated'),
        ([], False, False, 'unchanged'),
    ],
)
def test_build_task_result_statuses(
    targets: list[str],
    dry_run: bool,
    skipped: bool,
    expected: str,
) -> None:
    """Verify status precedence across skipped, dry_run, updated, and unchanged."""
    res = reporter.build_task_result(
        'demo',
        items_processed=3,
        targets_updated=targets,
        dry_run=dry_run,
        skipped=skipped,
    )
    assert res.status == expected


def test_format_table_renders_unicode_borders() -> None:
    """Verify stdlib Unicode table renders headers and rows cleanly."""
    rendered = reporter.format_table(['Task', 'Status'], [['stack', 'OK']])
    assert '╭─' in rendered
    assert '│ Task  │ Status │' in rendered
    assert '│ stack │ OK     │' in rendered
    assert '╰─' in rendered


def test_print_execution_summary_json_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify JSON report mode writes valid serialized TaskResult list."""
    sample = [
        reporter.TaskResult(
            task='stack',
            status='updated',
            items_processed=5,
            targets_updated=['README.md'],
            details={'badges': 5},
        ),
    ]
    reporter.print_execution_summary(sample, as_json=True)
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert len(parsed) == 1
    assert parsed[0]['task'] == 'stack'
    assert parsed[0]['targets_updated'] == ['README.md']


def test_update_local_readme_dry_run_and_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify local README is untouched on dry_run and updated otherwise."""
    readme = tmp_path / 'README.md'
    readme.write_text(
        'Top\n<!-- A:START -->\nold\n<!-- A:END -->\nBottom',
        encoding='utf-8',
    )
    monkeypatch.setattr(reporter, 'README_PATH', readme)

    assert reporter.update_local_readme(
        'new',
        '<!-- A:START -->',
        '<!-- A:END -->',
        dry_run=True,
    )
    assert 'old' in readme.read_text(encoding='utf-8')

    assert reporter.update_local_readme(
        'new',
        '<!-- A:START -->',
        '<!-- A:END -->',
        dry_run=False,
    )
    assert 'new' in readme.read_text(encoding='utf-8')

    assert not reporter.update_local_readme(
        'new',
        '<!-- A:START -->',
        '<!-- A:END -->',
        dry_run=False,
    )


def test_fetch_user_repositories_filters_and_caches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure forks and profile repo are excluded and API is called once."""
    github._REPOS_CACHE.clear()
    fake_repos = [
        {'name': 'briliov', 'fork': False, 'topics': ['meta']},
        {'name': 'forked-repo', 'fork': True, 'topics': ['python']},
        {'name': 'app-one', 'fork': False, 'topics': ['python', 'docker']},
    ]
    mock_req = MagicMock(return_value=fake_repos)
    monkeypatch.setattr(github, 'github_request', mock_req)

    first = github.fetch_user_repositories('briliov')
    second = github.fetch_user_repositories('briliov')

    assert len(first) == 1
    assert first[0]['name'] == 'app-one'
    assert first == second
    mock_req.assert_called_once()


def test_update_remote_repo_readme_sends_put_on_diff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify remote README update decodes base64, injects block, and PUTs."""
    raw_md = 'Title\n<!-- S:START -->\nold\n<!-- S:END -->'
    encoded = base64.b64encode(raw_md.encode('utf-8')).decode('ascii')

    def fake_request(
        url: str,
        method: str = 'GET',
        payload: dict | None = None,
    ) -> dict:
        if method == 'GET':
            return {'sha': 'abc123', 'content': encoded}
        assert method == 'PUT'
        assert payload is not None
        assert payload['message'] == 'DOCS | Update repository README section'
        decoded_new = base64.b64decode(payload['content']).decode('utf-8')
        assert 'fresh-html' in decoded_new
        return {'commit': {'sha': 'def456'}}

    monkeypatch.setattr(github, 'github_request', fake_request)
    assert github.update_remote_repo_readme(
        'briliov',
        'demo-repo',
        'fresh-html',
        '<!-- S:START -->',
        '<!-- S:END -->',
    )


def test_main_runs_registered_task_and_outputs_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify CLI dispatches registered task and prints JSON report."""

    def dummy_task(*, dry_run: bool = False) -> reporter.TaskResult:
        return reporter.build_task_result(
            'dummy',
            items_processed=3,
            targets_updated=['README.md'],
            dry_run=dry_run,
        )

    monkeypatch.setattr(cli_main, 'TASKS', {'dummy': dummy_task})
    monkeypatch.setattr(
        sys,
        'argv',
        ['profile-sync', '--task', 'dummy', '--dry-run', '--json-report'],
    )

    cli_main.main()
    data = json.loads(capsys.readouterr().out)
    assert data[0]['task'] == 'dummy'
    assert data[0]['status'] == 'dry_run'
    assert data[0]['items_processed'] == 3


def test_main_handles_task_exception_and_exits_nonzero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify failing task produces failed status and exits with code 1."""

    def broken_task(*, dry_run: bool = False) -> reporter.TaskResult:
        raise RuntimeError('boom')

    monkeypatch.setattr(cli_main, 'TASKS', {'broken': broken_task})
    monkeypatch.setattr(sys, 'argv', ['profile-sync', '--json-report'])

    with pytest.raises(SystemExit) as exc_info:
        cli_main.main()

    assert exc_info.value.code == 1
    data = json.loads(capsys.readouterr().out)
    assert data[0]['status'] == 'failed'
    assert 'boom' in data[0]['details']['error']


def test_inject_block_preserves_anchor_attributes_and_clears_empty() -> None:
    """Verify attributes on START marker are parsed, preserved, and empty collapses."""
    source = (
        'Intro\n'
        '<!-- TECH_STACK:START heading="Tech Stack" layout="inline" -->\n'
        'old\n'
        '<!-- TECH_STACK:END -->\n'
        'Footer'
    )
    opts = injector.extract_anchor_options(source, 'TECH_STACK')
    assert opts == {'heading': 'Tech Stack', 'layout': 'inline'}

    updated = injector.inject_block(
        source,
        '<h2>Tech Stack</h2>\n<p>badge</p>',
        '<!-- TECH_STACK:START -->',
        '<!-- TECH_STACK:END -->',
    )
    assert '<!-- TECH_STACK:START heading="Tech Stack" layout="inline" -->' in updated
    assert '<h2>Tech Stack</h2>' in updated

    cleared = injector.inject_block(
        updated,
        '',
        '<!-- TECH_STACK:START -->',
        '<!-- TECH_STACK:END -->',
    )
    assert (
        '<!-- TECH_STACK:START heading="Tech Stack" layout="inline" -->\n'
        '<!-- TECH_STACK:END -->'
    ) in cleared
