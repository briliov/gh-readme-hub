"""Markdown anchor parsing and block injection utilities."""

from __future__ import annotations

import re
from collections.abc import Callable

_ATTR_PATTERN = re.compile(r'([a-zA-Z0-9_-]+)\s*=\s*"([^"]*)"')


def extract_anchor_options(
    content: str,
    anchor_name: str,
) -> dict[str, str] | None:
    """Extract key-value attributes from an opening anchor marker."""
    start_re = re.compile(
        rf'<!--\s*{re.escape(anchor_name)}:START(?P<attrs>(?:\s+[^>]+?)?)\s*-->',
    )
    end_marker = f'<!-- {anchor_name}:END -->'

    match = start_re.search(content)
    if not match or end_marker not in content[match.end() :]:
        return None

    attrs_raw = match.group('attrs') or ''
    return dict(_ATTR_PATTERN.findall(attrs_raw))


def inject_block(
    content: str,
    new_block: str,
    start_marker: str,
    end_marker: str,
) -> str:
    """Replace content between markers while preserving start attributes."""
    anchor_base = start_marker.removeprefix('<!--').removesuffix('-->').strip()
    if anchor_base.endswith(':START'):
        anchor_name = anchor_base.removesuffix(':START').strip()
        start_re = re.compile(
            rf'<!--\s*{re.escape(anchor_name)}:START(?:\s+[^>]+?)?\s*-->',
        )
    else:
        start_re = re.compile(re.escape(start_marker))

    match = start_re.search(content)
    if not match or end_marker not in content[match.end() :]:
        msg = f'Markers {start_marker} and {end_marker} not found in target content.'
        raise ValueError(msg)

    matched_start = match.group(0)
    pattern = re.compile(
        rf'{re.escape(matched_start)}.*?{re.escape(end_marker)}',
        flags=re.DOTALL,
    )
    cleaned = new_block.strip()
    replacement = (
        f'{matched_start}\n{cleaned}\n{end_marker}'
        if cleaned
        else f'{matched_start}\n{end_marker}'
    )
    return pattern.sub(replacement, content, count=1)


def inject_all_blocks(
    content: str,
    anchor_name: str,
    renderer: Callable[[dict[str, str]], str],
) -> str:
    """Replace every matching anchor block in content using per-tag attributes."""
    end_marker = f'<!-- {anchor_name}:END -->'
    block_re = re.compile(
        rf'(?P<start><!--\s*{re.escape(anchor_name)}:START(?P<attrs>(?:\s+[^>]+?)?)\s*-->)'
        rf'.*?{re.escape(end_marker)}',
        flags=re.DOTALL,
    )

    if not block_re.search(content):
        msg = f'Anchor {anchor_name} not found in target content.'
        raise ValueError(msg)

    def _replace(match: re.Match[str]) -> str:
        start_tag = match.group('start')
        attrs = dict(_ATTR_PATTERN.findall(match.group('attrs') or ''))
        cleaned = renderer(attrs).strip()
        if cleaned:
            return f'{start_tag}\n{cleaned}\n{end_marker}'
        return f'{start_tag}\n{end_marker}'

    return block_re.sub(_replace, content)
