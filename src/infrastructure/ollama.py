"""Local Ollama embedding integration and deterministic fallback."""

from importlib import import_module
from typing import Protocol

from httpx import HTTPError
from ollama import ResponseError

from src.core.urgency import FallbackDecision, evaluate_fallback


class EmbeddingProvider(Protocol):
    """Small embedding interface used by the classifier."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed one or more texts."""

    def embed_query(self, text: str) -> list[float]:
        """Embed one text query."""


class _SafeOllamaEmbeddings:
    """Translate LangChain request failures to a stable service error."""

    def __init__(self, embeddings: EmbeddingProvider) -> None:
        self._embeddings = embeddings

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._embeddings.embed_documents(texts)
        except (HTTPError, ResponseError, TimeoutError, ConnectionError) as exc:
            raise OllamaUnavailableError(
                "Local Ollama did not return embeddings."
            ) from exc

    def embed_query(self, text: str) -> list[float]:
        try:
            return self._embeddings.embed_query(text)
        except (HTTPError, ResponseError, TimeoutError, ConnectionError) as exc:
            raise OllamaUnavailableError(
                "Local Ollama did not return an embedding."
            ) from exc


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
        return _SafeOllamaEmbeddings(
            embeddings_class(model=model, base_url=base_url)
        )
    except (TypeError, ValueError) as exc:
        raise OllamaUnavailableError(
            "Local Ollama embeddings could not be initialized."
        ) from exc


def ollama_fallback(redacted_text: str) -> FallbackDecision:
    """Apply the deterministic fallback after an Ollama embedding failure."""
    return evaluate_fallback(redacted_text)
