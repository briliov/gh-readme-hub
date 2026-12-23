# Synchronization Tasks (`core/tasks`)

Isolated task modules implementing `TaskProtocol` (`run(*, dry_run: bool = False) -> TaskResult`).

## Registered Tasks

### `stack` (`core/tasks/stack.py`)

Aggregates public repository topics across the user account, generates monochrome/brand SVG badges, and injects grouped HTML badge blocks into target `README.md` files.

- **Config**: `configs/stack.yml` (`ignore`, `aliases`, `groups`)
- **Builder**: `builders/badges` (`build_pipeline`, `resolve_icon_info`, `create_svg_badge`)
- **Markers**: `<!-- TECH_STACK:START -->` / `<!-- TECH_STACK:END -->`
- **Targets**:
  - Local profile `README.md` (relative `./assets/badges/<topic>.svg` paths)
  - Remote `README.md` files in owned repositories containing `TECH_STACK` markers (absolute `githubusercontent.com` URLs)
- **Output Details (`TaskResult.details`)**:
  - `badges_generated`: Number of resolved and rendered SVG badges
  - `ignored_count`: Count of topics skipped via `ignore` list
  - `missing_icons`: Sorted list of topics without a matching icon provider
  - `providers`: Breakdown of matched icons by source provider
