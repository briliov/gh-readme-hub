"""Local custom SVG icon provider."""

from __future__ import annotations

import base64
import re

from badges.config import CUSTOM_ICONS_DIR
from badges.providers.base import IconProvider, IconResult

_FILL_RE = re.compile(r'fill\s*=\s*["\'](#[0-9a-fA-F]{3,6})["\']')


class CustomProvider(IconProvider):
    """Resolve icons from the local assets/custom_icons directory."""

    name = 'Custom'

    def fetch(
        self,
        topic: str,
        brand_colors: dict[str, str],
    ) -> IconResult | None:
        """Return IconResult if <topic>.svg exists locally."""
        svg_path = CUSTOM_ICONS_DIR / f'{topic.lower()}.svg'
        if not svg_path.is_file():
            return None

        raw_bytes = svg_path.read_bytes()
        svg_text = raw_bytes.decode('utf-8', errors='replace')
        fill_match = _FILL_RE.search(svg_text)
        default_color = fill_match.group(1) if fill_match else '#8b949e'
        target_color = brand_colors.get(topic.lower(), default_color)

        encoded = base64.b64encode(raw_bytes).decode('ascii')
        data_uri = f'data:image/svg+xml;base64,{encoded}'
        return IconResult(
            provider=self.name,
            data_uri=data_uri,
            source_file=f'custom_icons/{topic.lower()}.svg',
            color=target_color,
        )
