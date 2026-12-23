"""Badge icon provider registry and pipeline."""

from __future__ import annotations

from badges.config import PROVIDER_ORDER
from badges.providers.base import IconProvider, IconResult
from badges.providers.custom import CustomProvider
from badges.providers.devicon import DeviconProvider
from badges.providers.explore import ExploreProvider
from badges.providers.simple_icons import SimpleIconsProvider

_REGISTRY: dict[str, type[IconProvider]] = {
    'Custom': CustomProvider,
    'Devicon': DeviconProvider,
    'SimpleIcons': SimpleIconsProvider,
    'Explore': ExploreProvider,
}


def build_pipeline() -> list[IconProvider]:
    """Instantiate enabled icon providers in configured priority order."""
    return [_REGISTRY[name]() for name in PROVIDER_ORDER if name in _REGISTRY]


def resolve_icon_info(
    topic: str,
    brand_colors: dict[str, str],
    pipeline: list[IconProvider],
) -> IconResult | None:
    """Resolve the first matching icon across configured providers."""
    for provider in pipeline:
        result = provider.fetch(topic, brand_colors)
        if result is not None:
            return result
    return None
