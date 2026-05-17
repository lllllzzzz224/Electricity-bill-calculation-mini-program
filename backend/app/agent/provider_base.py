from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProviderConfigError(Exception):
    pass


class ProviderCallError(Exception):
    pass


@dataclass(frozen=True)
class ProviderContext:
    model: str
    temperature: float


class AgentProvider(Protocol):
    name: str

    def generate_json(self, prompt: str, ctx: ProviderContext) -> str:
        ...
