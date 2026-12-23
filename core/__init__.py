"""Control plane package for GitHub profile and repository synchronization."""

from __future__ import annotations

import sys
from pathlib import Path

_BUILDERS_DIR = str(Path.cwd() / 'builders')
if _BUILDERS_DIR not in sys.path:
    sys.path.insert(0, _BUILDERS_DIR)
