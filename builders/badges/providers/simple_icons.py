from __future__ import annotations

import logging
import urllib.error
import urllib.request

from badges.config import SIMPLE_ICONS_URL
from badges.providers.base import IconProvider, IconResult
from badges.svg_builder import colorize_svg

logger = logging.getLogger(__name__)


class SimpleIconsProvider(IconProvider):
    """Provider fetching icons from Simple Icons."""

    name = 'SimpleIcons'

    def fetch(
        self,
        topic: str,
        brand_colors: dict[str, str],
    ) -> IconResult | None:
        """Fetch an SVG icon from Simple Icons."""
        clean_name = topic.replace('-', '')
        target_color = brand_colors.get(clean_name, '#ffffff')
        url = f'{SIMPLE_ICONS_URL}/{clean_name}.svg'
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                if response.status == 200:
                    data_uri = colorize_svg(response.read(), target_color)
                    return IconResult(
                        self.name,
                        data_uri,
                        f'{clean_name}.svg',
                        target_color,
                    )
        except urllib.error.HTTPError:
            return None
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            logger.warning('Error fetching SimpleIcon for %s: %s', topic, exc)
        return None
