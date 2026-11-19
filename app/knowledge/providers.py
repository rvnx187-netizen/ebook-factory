"""Interchangeable content provider interface; no external provider is enabled by default."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EditorialPrompt:
    topic: str
    audience: str
    difficulty: str
    objective: str
    chapter_title: str
    section: str


class ProviderUnavailableError(RuntimeError):
    """Raised when no real AI provider has been configured."""


class ContentProvider(Protocol):
    name: str
    configured: bool

    def generate(self, prompt: EditorialPrompt) -> str:
        """Return generated text for an editorial prompt."""


class UnconfiguredContentProvider:
    name = "unconfigured"
    configured = False

    def generate(self, prompt: EditorialPrompt) -> str:
        raise ProviderUnavailableError(
            "Nenhum provedor de IA está configurado. Configure um provedor real antes de gerar capítulos; "
            "nenhum conteúdo genérico foi produzido."
        )
