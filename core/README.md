# Core Orchestrator (`core`)

The `core` package coordinates configuration loading, GitHub API synchronization, HTML anchor injection, and execution reporting across all registered tasks.

## CLI Entrypoint (`core/__main__.py`)

```bash
PYTHONPATH=.:builders python -m core [--task NAME ...] [--dry-run] [--json]
```

- `--task`: Execute one or more specific tasks from `core.tasks.TASKS` (`stack`, `projects`). When omitted, all registered tasks run sequentially.
- `--dry-run`: Resolve icons, render HTML blocks, and log planned mutations without writing files or calling `PUT`/`DELETE` endpoints.
- `--json`: Emit structured `TaskResult` payloads to `stdout`.

## Registered Tasks (`core/tasks/`)

### 1. `stack` (`core/tasks/stack.py`)
- Collects public non-fork repositories and their topics via `core.utils.github.collect_topics_data`.
- Generates SVG badges into `assets/badges/<topic>.svg` using `builders/badges`.
- Audits uncategorized topics (`Unsorted`), missing icons (`unresolved`), and repositories without `TECH_STACK` markers (`unlinked_repos`) in `configs/stack.yml`.
- Updates `README.md` across the profile and every linked repository.

### 2. `projects` (`core/tasks/projects.py`)
- Loads showcase definitions from `configs/projects.yml` (`title`, `desc`, `limit`, `columns`, `statuses`, `tags`).
- Filters repositories by `topics`, `prefix`, `exclude`, or fallback `other: true` rules.
- Normalizes statuses strictly against the `statuses` allow-list in `configs/projects.yml` (discarding unlisted status tags).
- For leaf tags (without `groups`), renders a repository table directly into the matching `<!-- PROJECTS:START tag="..." -->` anchor and writes `projects/<tag>/README.md`.
- For branch tags (with `groups`), renders a summary directory row (`Category [N projects]`, `Description`, optional `Key Stack`) in the parent anchor and recursively generates `projects/<tag>/<group>/README.md` pages with relative breadcrumbs (`Profile / Projects / ...`).

## Core Utilities (`core/utils/`)

- **`github.py`**: GitHub REST API wrapper supporting case-insensitive README resolution (`/repos/{owner}/{repo}/readme`), remote README updates (`update_remote_repo_readme`), and recursive directory synchronization (`sync_remote_repo_files`).
- **`injector.py`**: Parses key-value attributes from opening HTML comment markers (`extract_anchor_options`) and replaces single (`inject_block`) or multiple (`inject_all_blocks`) blocks in-place.
- **`reporter.py`**: Formats Unicode Rich tables into an isolated string buffer (`format_table`), appends clickable links to `GITHUB_STEP_SUMMARY`, and prints final execution summaries.
