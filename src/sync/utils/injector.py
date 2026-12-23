"""Pure markdown anchor replacement utilities."""

from __future__ import annotations

import re


def inject_block(
    content: str,
    rendered_block: str,
    start_marker: str,
    end_marker: str,
) -> str:
    """Replace content between start and end markers in markdown text."""
    pattern = re.compile(
        rf'({re.escape(start_marker)})(.*?)({re.escape(end_marker)})',
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(
            f'Markers {start_marker} and {end_marker} not found in target content.',
        )
    return pattern.sub(rf'\1\n{rendered_block}\n\3', content)
