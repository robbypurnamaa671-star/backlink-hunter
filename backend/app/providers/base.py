"""Extension point for optional third-party SEO data.

Nothing here is enabled by default, and nothing requires a key. To add a
provider later (for example a backlink or traffic API you choose to pay for):

1. Subclass ``MetricsProvider`` in a new module in this package.
2. Implement ``fetch_metrics`` returning ``ExternalMetric`` items, each tagged
   with the provider's own name and metric name (e.g. "Moz DA").
3. Register it with ``register(...)`` and enable it in Settings.

External metrics are stored and shown under their provider's name, separate
from the Backlink Hunter Quality Score, so the two are never confused.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ExternalMetric:
    provider: str
    name: str
    value: Optional[float]
    unit: Optional[str] = None
    fetched_at: Optional[str] = None


class MetricsProvider(ABC):
    name: str = "base"
    requires_api_key: bool = False

    def is_configured(self) -> bool:
        return not self.requires_api_key

    @abstractmethod
    async def fetch_metrics(self, domain: str) -> list[ExternalMetric]:
        """Return metrics for a domain. Return [] when unavailable."""


_registry: dict[str, MetricsProvider] = {}


def register(provider: MetricsProvider) -> None:
    _registry[provider.name] = provider


def available_providers() -> list[dict]:
    return [
        {"name": p.name, "requires_api_key": p.requires_api_key, "configured": p.is_configured()}
        for p in _registry.values()
    ]


def enabled_providers() -> list[MetricsProvider]:
    return [p for p in _registry.values() if p.is_configured()]
