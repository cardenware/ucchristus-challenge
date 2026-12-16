import unittest
from unittest.mock import Mock

from httpx import ConnectError

from src.infrastructure.ollama import (
    OllamaUnavailableError,
    _SafeOllamaEmbeddings,
)


class TestSafeOllamaEmbeddings(unittest.TestCase):
    def test_connection_error_becomes_service_unavailable(self):
        provider = _SafeOllamaEmbeddings(
            Mock(embed_query=Mock(side_effect=ConnectError("offline")))
        )

        with self.assertRaises(OllamaUnavailableError):
            provider.embed_query("texto anonimizado")

    def test_unexpected_errors_are_not_hidden(self):
        provider = _SafeOllamaEmbeddings(
            Mock(embed_query=Mock(side_effect=RuntimeError("bug")))
        )

        with self.assertRaisesRegex(RuntimeError, "bug"):
            provider.embed_query("texto anonimizado")


if __name__ == "__main__":
    unittest.main()
