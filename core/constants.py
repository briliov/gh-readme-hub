"""Shared constants, file paths, and markdown anchor markers."""

from __future__ import annotations

import os
from pathlib import Path


def _load_local_dotenv() -> None:
    """Load key=value pairs from local .env file if present."""
    env_file = Path.cwd() / '.env'
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, val = line.split('=', 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_local_dotenv()

TOKEN: str | None = os.getenv('GITHUB_TOKEN')

REPO_ROOT: Path = Path.cwd()
README_PATH: Path = REPO_ROOT / 'README.md'
CONFIGS_DIR: Path = REPO_ROOT / 'configs'
STACK_CONFIG_PATH: Path = CONFIGS_DIR / 'stack.yml'
PROJECTS_CONFIG_PATH: Path = CONFIGS_DIR / 'projects.yml'
BADGES_DIR: Path = REPO_ROOT / 'assets' / 'badges'
CUSTOM_ICONS_DIR: Path = REPO_ROOT / 'assets' / 'custom_icons'

STACK_START_MARKER: str = '<!-- TECH_STACK:START -->'
STACK_END_MARKER: str = '<!-- TECH_STACK:END -->'
PROJECTS_START_MARKER: str = '<!-- PROJECTS:START -->'
PROJECTS_END_MARKER: str = '<!-- PROJECTS:END -->'
KNOWLEDGE_START_MARKER: str = '<!-- KNOWLEDGE:START -->'
KNOWLEDGE_END_MARKER: str = '<!-- KNOWLEDGE:END -->'

GITHUB_WEB_URL: str = 'https://github.com'
GITHUB_API_URL: str = 'https://' + '.'.join(('api', 'github', 'com'))
RAW_GITHUB_URL: str = 'https://raw.githubusercontent.com'

DEVICON_META_URL: str = f'{RAW_GITHUB_URL}/devicons/devicon/master/devicon.json'
PROVIDER_ORDER: tuple[str, ...] = (
    'Custom',
    'Devicon',
    'SimpleIcons',
    'Explore',
)
PROJECTS_DOCS_DIR: Path = REPO_ROOT / 'projects'
REPOS_CONFIG_PATH: Path = REPO_ROOT / 'configs' / 'repos.yml'
