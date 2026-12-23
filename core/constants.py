"""Shared constants, file paths, and markdown anchor markers."""

from __future__ import annotations

import os
from pathlib import Path

TOKEN: str | None = os.getenv('GITHUB_TOKEN')

REPO_ROOT: Path = Path.cwd()
README_PATH: Path = REPO_ROOT / 'README.md'
CONFIGS_DIR: Path = REPO_ROOT / 'configs'
STACK_CONFIG_PATH: Path = CONFIGS_DIR / 'stack.yml'
PROJECTS_CONFIG_PATH: Path = CONFIGS_DIR / 'projects.json'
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
RAW_GITHUB_URL: str = 'https://' + '.'.join(('raw', 'githubusercontent', 'com'))

DEVICON_META_URL: str = f'{RAW_GITHUB_URL}/devicons/devicon/master/devicon.json'
PROVIDER_ORDER: tuple[str, ...] = ('Custom', 'Devicon', 'SimpleIcons', 'Explore')
