import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from httpx import ConnectError
from ollama import ResponseError

from src.infrastructure.ollama import (
    ExplanationGenerationError,
    OllamaUnavailableError,
    _SafeOllamaExplanationProvider,
    _SafeOllamaEmbeddings,
    create_explanation_provider,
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


class TestSafeOllamaExplanationProvider(unittest.TestCase):
    def test_returns_only_an_exact_short_excerpt(self):
        redacted_text = "Dolor torácico persistente desde ayer."
        chat_model = Mock(
            invoke=Mock(
                return_value=SimpleNamespace(
                    content=json.dumps(
                        {"evidence": "Dolor torácico persistente"}
                    )
                )
            )
        )
        provider = _SafeOllamaExplanationProvider(chat_model)

        evidence = provider.select_evidence(redacted_text)

        self.assertEqual(evidence, "Dolor torácico persistente")
        self.assertIn("texto anonimizado", chat_model.invoke.call_args.args[0])

    def test_rejects_invented_or_overlong_evidence(self):
        redacted_text = (
            "uno dos tres cuatro cinco seis siete ocho nueve diez once "
            "doce trece"
        )
        for evidence in (
            "Síntoma no presente en el texto",
            redacted_text,
        ):
            with self.subTest(evidence=evidence):
                provider = _SafeOllamaExplanationProvider(
                    Mock(
                        invoke=Mock(
                            return_value=SimpleNamespace(
                                content=json.dumps({"evidence": evidence})
                            )
                        )
                    )
                )
                with self.assertRaises(ExplanationGenerationError):
                    provider.select_evidence(
                        redacted_text,
                    )

    def test_invalid_json_becomes_explanation_error(self):
        provider = _SafeOllamaExplanationProvider(
            Mock(invoke=Mock(return_value=SimpleNamespace(content="no-json")))
        )

        with self.assertRaises(ExplanationGenerationError):
            provider.select_evidence("Texto anonimizado.")

    def test_connection_error_becomes_explanation_error(self):
        provider = _SafeOllamaExplanationProvider(
            Mock(invoke=Mock(side_effect=ConnectError("offline")))
        )

        with self.assertRaises(ExplanationGenerationError):
            provider.select_evidence("Texto anonimizado.")

    def test_missing_model_becomes_explanation_error(self):
        provider = _SafeOllamaExplanationProvider(
            Mock(
                invoke=Mock(
                    side_effect=ResponseError("model not found", 404)
                )
            )
        )

        with self.assertRaises(ExplanationGenerationError):
            provider.select_evidence("Texto anonimizado.")

    def test_remote_endpoint_is_rejected(self):
        with self.assertRaises(OllamaUnavailableError):
            create_explanation_provider(base_url="https://example.com")

    @patch("langchain_ollama.ChatOllama")
    def test_default_model_and_endpoint_come_from_settings(self, chat_ollama):
        with (
            patch(
                "src.infrastructure.ollama.OLLAMA_EXPLANATION_MODEL",
                "test-explanation-model",
            ),
            patch(
                "src.infrastructure.ollama.OLLAMA_BASE_URL",
                "http://127.0.0.1:11434",
            ),
        ):
            create_explanation_provider()

        chat_ollama.assert_called_once_with(
            model="test-explanation-model",
            base_url="http://127.0.0.1:11434",
            temperature=0,
            format="json",
        )


if __name__ == "__main__":
    unittest.main()
