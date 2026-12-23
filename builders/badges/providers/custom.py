from __future__ import annotations

from badges.config import CUSTOM_ICONS_DIR
from badges.providers.base import IconProvider, IconResult
from badges.svg_builder import colorize_svg


class CustomProvider(IconProvider):
    """Provider loading local SVG files from assets/custom_icons."""

    name = 'Custom'

    def fetch(
        self, topic: str, brand_colors: dict[str, str],
    ) -> IconResult | None:
        """Load a custom local SVG icon if present on disk."""
        custom_path = CUSTOM_ICONS_DIR / f'{topic}.svg'
        if custom_path.is_file():
            clean_name = topic.replace('-', '')
            target_color = brand_colors.get(clean_name, '#ffffff')
            data_uri = colorize_svg(custom_path.read_bytes(), target_color)
            return IconResult(
                provider=self.name,
                data_uri=data_uri,
                color=target_color,
                source_file=f'custom_icons/{topic}.svg',
            )
        return None
