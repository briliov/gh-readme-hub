"""Base interfaces for SVG icon providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class IconResult:
    """Resolved icon payload returned by a provider."""

    provider: str
    data_uri: str
    source_file: str
    color: str


class IconProvider(ABC):
    """Abstract base class for technology icon providers."""

    name: str

    @abstractmethod
    def fetch(
        self,
        topic: str,
        brand_colors: dict[str, str],
    ) -> IconResult | None:
        """Fetch and prepare an icon result for the given topic."""
