from __future__ import annotations

import logging
import urllib.error
import urllib.request

from badges.config import DEVICON_CDN_URL
from badges.providers.base import IconProvider, IconResult
from badges.svg_builder import colorize_svg

logger = logging.getLogger(__name__)


class DeviconProvider(IconProvider):
    """Provider fetching icons from Devicon CDN."""

    name = 'Devicon'

    def fetch(
        self,
        topic: str,
        brand_colors: dict[str, str],
    ) -> IconResult | None:
        """Fetch an SVG icon from Devicon."""
        clean_name = topic.replace('-', '')
        target_color = brand_colors.get(clean_name, '#ffffff')
        for variant in ('plain', 'line', 'original'):
            url = f'{DEVICON_CDN_URL}/{clean_name}/{clean_name}-{variant}.svg'
            try:
                with urllib.request.urlopen(url, timeout=10) as response:
                    if response.status == 200:
                        data_uri = colorize_svg(response.read(), target_color)
                        return IconResult(
                            self.name,
                            data_uri,
                            f'{clean_name}-{variant}.svg',
                            target_color,
                        )
            except urllib.error.HTTPError:
                continue
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                logger.warning('Error fetching Devicon for %s: %s', topic, exc)
                break
        return None
