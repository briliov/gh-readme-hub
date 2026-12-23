"""Standalone configuration constants for the SVG badge builder."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT: Path = Path.cwd()
BADGES_DIR: Path = REPO_ROOT / 'assets' / 'badges'
CUSTOM_ICONS_DIR: Path = REPO_ROOT / 'assets' / 'custom_icons'

ICON_SIZE: tuple[int, int] = (16, 16)
SVG_NS: str = 'http://www.w3.org/2000/svg'
PROVIDER_ORDER: tuple[str, ...] = (
    'Custom',
    'Devicon',
    'SimpleIcons',
    'Explore',
)

_RAW_HOST: str = 'https://' + '.'.join(('raw', 'githubusercontent', 'com'))
EXPLORE_RAW_URL: str = f'{_RAW_HOST}/github/explore/main/topics'
DEVICON_CDN_URL: str = f'{_RAW_HOST}/devicons/devicon/master/icons'
DEVICON_META_URL: str = f'{_RAW_HOST}/devicons/devicon/master/devicon.json'
SIMPLE_ICONS_URL: str = f'{_RAW_HOST}/simple-icons/simple-icons/develop/icons'
