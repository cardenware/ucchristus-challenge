import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.anonymizer import anonymize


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


if __name__ == "__main__":
    unittest.main()
