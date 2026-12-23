"""Unit tests for the core orchestration package."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import __main__ as cli_main
from core.utils import github, injector, reporter


class TestInjector(unittest.TestCase):
    """Tests for anchor-based markdown replacement."""

    def test_inject_block_replaces_inner_content(self) -> None:
        """Replace content strictly between start and end markers."""
        source = (
            '# Title\n'
            '<!-- TEST:START -->\n'
            'old content\n'
            '<!-- TEST:END -->\n'
            'Footer'
        )
        result = injector.inject_block(
            source, 'new content', '<!-- TEST:START -->', '<!-- TEST:END -->',
        )
        expected = (
            '# Title\n'
            '<!-- TEST:START -->\n'
            'new content\n'
            '<!-- TEST:END -->\n'
            'Footer'
        )
        self.assertEqual(result, expected)

    def test_inject_block_raises_when_markers_missing(self) -> None:
        """Raise ValueError when target markers do not exist."""
        with self.assertRaises(ValueError):
            injector.inject_block(
                'Plain markdown without anchors',
                'payload',
                '<!-- MISSING:START -->',
                '<!-- MISSING:END -->',
            )


class TestReporter(unittest.TestCase):
    """Tests for TaskResult builder, JSON summary, and local README updates."""

    def test_build_task_result_statuses(self) -> None:
        """Resolve execution status according to flags and updated targets."""
        res_skipped = reporter.build_task_result(
            'demo', items_processed=0, targets_updated=[], skipped=True,
        )
        res_dry = reporter.build_task_result(
            'demo', items_processed=5, targets_updated=['README.md'], dry_run=True,
        )
        res_updated = reporter.build_task_result(
            'demo', items_processed=5, targets_updated=['README.md'],
        )
        res_unchanged = reporter.build_task_result(
            'demo', items_processed=5, targets_updated=[],
        )

        self.assertEqual(res_skipped.status, 'skipped')
        self.assertEqual(res_dry.status, 'dry_run')
        self.assertEqual(res_updated.status, 'updated')
        self.assertEqual(res_unchanged.status, 'unchanged')

    def test_update_local_readme_respects_dry_run(self) -> None:
        """Write changes only when dry_run is False."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            readme = Path(tmp_dir) / 'README.md'
            readme.write_text(
                '<!-- SEC:START -->\nold\n<!-- SEC:END -->\n',
                encoding='utf-8',
            )
            with patch.object(reporter, 'README_PATH', readme):
                changed_dry = reporter.update_local_readme(
                    'new', '<!-- SEC:START -->', '<!-- SEC:END -->', dry_run=True,
                )
                self.assertTrue(changed_dry)
                self.assertIn('old', readme.read_text(encoding='utf-8'))

                changed_real = reporter.update_local_readme(
                    'new', '<!-- SEC:START -->', '<!-- SEC:END -->', dry_run=False,
                )
                self.assertTrue(changed_real)
                self.assertIn('new', readme.read_text(encoding='utf-8'))

                changed_again = reporter.update_local_readme(
                    'new', '<!-- SEC:START -->', '<!-- SEC:END -->', dry_run=False,
                )
                self.assertFalse(changed_again)

    def test_print_execution_summary_json_output(self) -> None:
        """Emit valid JSON array when as_json is enabled."""
        sample = [
            reporter.TaskResult(
                task='stack',
                status='updated',
                items_processed=10,
                targets_updated=['README.md'],
                details={'badges': 10},
            ),
        ]
        buffer = io.StringIO()
        with patch('sys.stdout', buffer):
            reporter.print_execution_summary(sample, as_json=True)

        parsed = json.loads(buffer.getvalue())
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]['task'], 'stack')
        self.assertEqual(parsed[0]['status'], 'updated')


class TestGithubClient(unittest.TestCase):
    """Tests for repository caching and filtering."""

    def setUp(self) -> None:
        """Clear repository cache before each test."""
        github._REPOS_CACHE.clear()

    def test_fetch_user_repositories_caches_and_filters(self) -> None:
        """Exclude forks and profile repo, and reuse cached response."""
        mock_payload = [
            {'name': 'briliov', 'fork': False, 'topics': []},
            {'name': 'forked-lib', 'fork': True, 'topics': ['python']},
            {'name': 'gh-readme-hub', 'fork': False, 'topics': ['python']},
        ]
        with patch.object(
            github, 'github_request', return_value=mock_payload,
        ) as mock_req:
            first = github.fetch_user_repositories('briliov')
            second = github.fetch_user_repositories('briliov')

        self.assertEqual(mock_req.call_count, 1)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]['name'], 'gh-readme-hub')
        self.assertEqual(first, second)


class TestDispatcher(unittest.TestCase):
    """Tests for CLI dispatcher routing and error isolation."""

    def test_dispatcher_isolates_task_failures(self) -> None:
        """Continue executing remaining tasks if one raises an exception."""

        def broken_task(*, dry_run: bool = False) -> reporter.TaskResult:
            raise RuntimeError('Network timeout')

        def healthy_task(*, dry_run: bool = False) -> reporter.TaskResult:
            return reporter.TaskResult(
                task='healthy', status='dry_run' if dry_run else 'updated',
            )

        fake_tasks = {'broken': broken_task, 'healthy': healthy_task}
        buffer = io.StringIO()

        with (
            patch.object(cli_main, 'TASKS', fake_tasks),
            patch('sys.argv', ['profile-sync', '--dry-run', '--json-report']),
            patch('sys.stdout', buffer),
            self.assertRaises(SystemExit) as exit_ctx,
        ):
            cli_main.main()

        self.assertEqual(exit_ctx.exception.code, 1)
        report = json.loads(buffer.getvalue())
        statuses = {item['task']: item['status'] for item in report}
        self.assertEqual(statuses['broken'], 'failed')
        self.assertEqual(statuses['healthy'], 'dry_run')


if __name__ == '__main__':
    unittest.main()
