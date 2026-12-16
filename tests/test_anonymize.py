import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.anonymizer import anonymize
from src.core.preprocessing import AnonymizationError


class TestAnonymize(unittest.TestCase):
    @patch("src.anonymizer._load_nlp")
    def test_redacts_email_rut_and_phone(self, load_nlp):
        load_nlp.return_value.return_value = SimpleNamespace(ents=[])
        text = (
            "Correo prueba@example.invalid, RUT 12.345.678-5, "
            "teléfono +56 9 5550 1234."
        )

        result = anonymize(text)

        self.assertIn("[EMAIL]", result)
        self.assertIn("[RUT]", result)
        self.assertIn("[PHONE]", result)
        self.assertNotIn("prueba@example.invalid", result)
        self.assertNotIn("12.345.678-5", result)
        self.assertNotIn("+56 9 5550 1234", result)

    @patch("src.anonymizer._load_nlp")
    def test_redacts_person_entity(self, load_nlp):
        text = "Paciente Catalina Muñoz Ortiz."
        start = text.index("Catalina")
        entity = SimpleNamespace(
            start_char=start,
            end_char=start + len("Catalina Muñoz Ortiz"),
            label_="PER",
        )
        load_nlp.return_value.return_value = SimpleNamespace(ents=[entity])

        result = anonymize(text)

        self.assertEqual(result, "Paciente [PERSONA].")
        self.assertNotIn("Catalina Muñoz Ortiz", result)

    @patch("src.anonymizer._load_nlp")
    def test_preserves_text_without_detected_sensitive_data(self, load_nlp):
        load_nlp.return_value.return_value = SimpleNamespace(ents=[])
        text = "Derivación para control de rutina."

        self.assertEqual(anonymize(text), text)

    @patch("src.anonymizer._load_nlp")
    def test_merges_overlapping_entity_ranges(self, load_nlp):
        text = "Paciente juan.perez@example.com 12.345.678-5."
        email_start = text.index("juan")
        rut_start = text.index("12.")
        load_nlp.return_value.return_value = SimpleNamespace(
            ents=[
                SimpleNamespace(
                    start_char=email_start,
                    end_char=email_start + len("juan.perez@example.com"),
                    label_="PER",
                )
            ]
        )

        result = anonymize(text)

        self.assertIn("[EMAIL]", result)
        self.assertIn("[RUT]", result)
        self.assertNotIn("juan.perez@example.com", result)
        self.assertNotIn("12.345.678-5", result)

    @patch("src.anonymizer._load_nlp")
    def test_model_failure_is_fail_closed(self, load_nlp):
        load_nlp.side_effect = RuntimeError("spaCy unavailable")

        with self.assertRaises(AnonymizationError):
            anonymize("Paciente con dolor de pecho.")


if __name__ == "__main__":
    unittest.main()
