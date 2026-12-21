# Projects Data Aggregator

Self-contained module that fetches public owner repositories via the GitHub REST API, filters them by regex patterns, and returns normalized JSON data.

## Structure

```text
builders/projects/
├── build.py       # API client, regex filter, normalizer, and CLI entrypoint
├── config.json    # Default source, query filters, and tag parsing rules
├── install.sh     # Local shell alias installer (set-projects)
└── README.md      # Module specification
```

## Usage

Print normalized JSON payload for auto-detected repository owner:

```bash
./builders/projects/build.py
```

Filter by repository name pattern or override target user:

```bash
./builders/projects/build.py -u briliov -n "^practicum-" -t "" -o projects.json
```

Import in Python pipeline:

```python
from builders.projects.build import collect_projects

data = collect_projects()
```
