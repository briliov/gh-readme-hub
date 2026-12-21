<!-- markdownlint-configure-file { "MD033": false } -->

# Projects Table Builder

Self-contained module that fetches public owner repositories via the GitHub REST API, filters them by marker topic, and renders an HTML `<table>` for profile injection.

## Structure

```text
builders/projects/
├── build.py       # API client, filtering logic, and CLI entrypoint
├── config.json    # Declarative filter, sorting, and status mapping rules
└── README.md      # Module specification
```

## Usage

Run directly without extra arguments (reads local `config.json` automatically):

```bash
python3 builders/projects/build.py
```

Import in synchronization pipeline:

```python
from builders.projects.build import build_projects_table

html_table = build_projects_table()
```

## Repository Contract

Configure the GitHub **About** section of each public repository:

- **Description:** Concise summary rendered in `Architecture & Scope`.
- **Marker Topic:** `showcase`
- **Status Topic (optional):** `status-<key>` (`status-active`, `status-mvp`, `status-wip`, `status-archived`). Defaults to `Active`.
- **Tech Stack Topics:** Remaining topics (excluding `ignore_topics`) render inline as the stack.
