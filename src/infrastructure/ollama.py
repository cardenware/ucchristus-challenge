"""Local Ollama embedding adapter."""

from httpx import HTTPError

from src.application.ports import EmbeddingProvider
from src.config.settings import OLLAMA_BASE_URL, OLLAMA_MODEL


class _SafeOllamaEmbeddings:
    """Translate LangChain request failures to a stable service error."""

    def __init__(self, embeddings: EmbeddingProvider) -> None:
        self._embeddings = embeddings

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._embeddings.embed_documents(texts)
        except (HTTPError, TimeoutError, ConnectionError) as exc:
            raise OllamaUnavailableError(
                "Local Ollama did not return embeddings."
            ) from exc

    def embed_query(self, text: str) -> list[float]:
        try:
            return self._embeddings.embed_query(text)
        except (HTTPError, TimeoutError, ConnectionError) as exc:
            raise OllamaUnavailableError(
                "Local Ollama did not return an embedding."
            ) from exc


class OllamaUnavailableError(RuntimeError):
    """Raised when local Ollama or LangChain is unavailable."""


def create_embeddings(
    model: str = OLLAMA_MODEL,
    base_url: str = OLLAMA_BASE_URL,
) -> EmbeddingProvider:
    try:
        from langchain_ollama import OllamaEmbeddings
    except ImportError as exc:
        raise OllamaUnavailableError(
            "The LangChain Ollama integration is unavailable."
        ) from exc

    try:
        return _SafeOllamaEmbeddings(
            OllamaEmbeddings(model=model, base_url=base_url)
        )
    except (TypeError, ValueError) as exc:
        raise OllamaUnavailableError(
            "Local Ollama embeddings could not be initialized."
        ) from exc
