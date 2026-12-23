# Sync Control Plane (`core`)

Central orchestration package for synchronizing GitHub profile and repository `README.md` sections via HTML comment anchors.

## Directory Structure

```text
core/
├── __init__.py
├── __main__.py        # CLI dispatcher (--task, --dry-run, --json-report)
├── constants.py       # Repository paths, API endpoints, and anchor markers
├── tasks/             # Isolated synchronization scenarios per README block
│   └── __init__.py    # Task registry (TASKS) and TaskRunner contract
└── utils/             # Shared infrastructure utilities
    ├── gitcore.py      # Cached GitHub API client and remote README updater
    ├── injector.py    # Pure anchor-based HTML block replacement
    └── reporter.py    # Stdlib console tables, TaskResult model, and local I/O
```

## Execution Flow

1. **CLI Dispatch (`__main__.py`)**: Parses `--task`, `--dry-run`, and `--json-report` flags, runs registered tasks from `core.tasks.TASKS`, and catches runtime exceptions per task so a single failure does not abort remaining tasks.
2. **Data Fetching (`utils/gitcore.py`)**: Fetches public non-fork repositories once per run (`_REPOS_CACHE`) and updates remote `README.md` files via GitHub Contents API only when content changes.
3. **Anchor Injection (`utils/injector.py`)**: Replaces content strictly between `<!-- ANCHOR:START -->` and `<!-- ANCHOR:END -->` markers, raising `ValueError` if markers are missing.
4. **Structured Feedback (`utils/reporter.py`)**: Every task returns a `TaskResult` object rendered either as a Unicode summary table in logs or as machine-readable JSON to `stdout`.

## CLI Usage

```bash
# Run all registered tasks in preview mode without writing files
PYTHONPATH=.:builders python3 -m core --dry-run

# Run specific tasks and emit JSON execution summary
PYTHONPATH=.:builders python3 -m core --task stack projects --json-report
```

## Adding a New Task

1. Create `core/tasks/<domain>.py` exposing `run(*, dry_run: bool = False) -> TaskResult`.
2. Use `build_task_result(...)` from `core.utils.reporter` to standardize status reporting (`updated`, `unchanged`, `dry_run`, `skipped`).
3. Register the task in `core/tasks/__init__.py` under `TASKS['<domain>']`.
