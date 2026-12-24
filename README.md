# gh-readme-hub

Automated GitHub profile and repository README builder. Generates custom SVG technology badges, dynamic ASCII/SVG headers, and hierarchical project showcase pages driven by declarative YAML configurations and HTML comment anchors.

<p align="center">
  <img src="assets/banner/banner.svg" alt="BRILIOV" />
</p>

## Key Features

- **Tech Stack Badges (`stack`):** Resolves repository topics across Custom SVG, Devicon, and Simple Icons providers, generates flat SVG badges into `assets/badges/`, categorizes them via `configs/stack.yml`, and injects badge blocks into profile and repository READMEs.
- **Hierarchical Project Showcases (`projects`):** Aggregates repositories by tag, prefix, or topic rules from `configs/projects.yml`, renders summary tables, and generates multi-level `projects/**/README.md` pages with relative breadcrumb navigation inside the target repository.
- **ASCII & SVG Banner Generator (`banner`):** Builds crisp monospace ASCII art and rendered SVG headers with customizable color palettes (`builders/banner`).
- **Multi-Anchor Injection & Reporting:** Preserves inline anchor attributes (`layout`, `heading`, `collapsible`, `tag`), supports multiple markers per document, and outputs Rich summary tables plus GitHub Actions Step Summaries.

## Repository Structure

```text
gh-readme-hub/
├── assets/
│   ├── badges/          # Auto-generated SVG technology badges
│   ├── banner/          # Generated profile banner assets (svg, txt, zsh)
│   └── custom_icons/    # Monochrome/brand SVG overrides for custom topics
├── builders/
│   ├── badges/          # Icon provider pipeline and SVG badge renderer
│   ├── banner/          # FIGlet/ASCII-to-SVG banner builder
│   └── projects/        # GitHub repository collector and normalizer
├── configs/
│   ├── projects.yml     # Showcase tags, nested groups, columns, and allowed statuses
│   └── stack.yml        # Topic aliases, categories, ignore list, and audit sections
├── core/
│   ├── tasks/           # Synchronization tasks (`stack`, `projects`)
│   └── utils/           # GitHub Contents API client, multi-anchor injector, Rich reporter
└── tests/               # Pytest unit and integration test suites
```

## Quick Start

1. **Create a virtual environment and install dependencies:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables (`.env`):**
   ```env
   GITHUB_TOKEN=ghp_your_personal_access_token
   GITHUB_USERNAME=your_username
   ```

3. **Run synchronization tasks locally:**
   ```bash
   # Preview changes without modifying local files or remote repositories
   PYTHONPATH=.:builders python -m core --dry-run

   # Run specific task(s)
   PYTHONPATH=.:builders python -m core --task stack
   PYTHONPATH=.:builders python -m core --task projects

   # Output machine-readable JSON report
   PYTHONPATH=.:builders python -m core --json
   ```

## Supported HTML Anchors

Place paired HTML comment markers in any target `README.md`:

| Anchor | Supported Attributes | Description |
| :--- | :--- | :--- |
| `<!-- TECH_STACK:START -->` | `layout="table\|inline"`, `heading="..."`, `collapsible="true"`, `open="true"` | Injects grouped technology table or compact inline badge strip. |
| `<!-- PROJECTS:START -->` | `tag="<key_in_projects_yml>"` | Injects project table or directory index and syncs nested `projects/**/README.md` pages. |
