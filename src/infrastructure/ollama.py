"""Local Ollama embedding integration and deterministic fallback."""

from importlib import import_module
from typing import Protocol

from src.core.urgency import FallbackDecision, evaluate_fallback


class EmbeddingProvider(Protocol):
    """Small embedding interface used by the classifier."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed one or more texts."""

    def embed_query(self, text: str) -> list[float]:
        """Embed one text query."""


class OllamaUnavailableError(RuntimeError):
    """Raised when local Ollama or LangChain is unavailable."""


def create_embeddings(
    model: str = "embeddinggemma-2:latest",
    base_url: str = "http://localhost:11434",
) -> EmbeddingProvider:
    """Create LangChain embeddings for a local Ollama endpoint.

    :param model: Ollama embedding model name.
    :param base_url: Local-only Ollama endpoint.
    :returns: A LangChain-compatible embedding provider.
    :raises OllamaUnavailableError: When the LangChain Ollama integration or
        Ollama configuration is unavailable.
    """
    if not base_url.startswith("http://localhost") and not base_url.startswith(
        "http://127.0.0.1"
    ):
        raise OllamaUnavailableError(
            "The Ollama endpoint must be local."
        )

    try:
        module = import_module("langchain_ollama")
        embeddings_class = getattr(module, "OllamaEmbeddings")
    except (ImportError, AttributeError) as exc:
        raise OllamaUnavailableError(
            "The LangChain Ollama integration is unavailable."
        ) from exc

    try:
        return embeddings_class(model=model, base_url=base_url)
    except Exception as exc:
        raise OllamaUnavailableError(
            "Local Ollama embeddings could not be initialized."
        ) from exc


def ollama_fallback(redacted_text: str) -> FallbackDecision:
    """Apply the deterministic fallback after an Ollama embedding failure."""
    return evaluate_fallback(redacted_text)
