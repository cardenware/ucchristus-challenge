"""End-to-end and evaluation checks for the referral prototype."""

import csv
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from src.anonymizer import anonymize
from src.challenge import run_batch
from src.core.urgency import evaluate_fallback
from src.infrastructure.loaders import load_labels, load_referrals
from src.core.preprocessing import PATTERNS


ROOT = Path(__file__).resolve().parents[1]
REFERRALS = ROOT / "06_derivaciones" / "derivaciones.csv"
LABELS = ROOT / "06_derivaciones" / "etiquetas.csv"


class TestReferralEvaluation(unittest.TestCase):
    @patch("src.anonymizer._load_nlp")
    def test_ten_pii_referrals_leave_no_contact_values(self, load_nlp):
        load_nlp.return_value.return_value = SimpleNamespace(ents=[])
        referrals = load_referrals(REFERRALS)
        pii_ids = {
            "DER-014",
            "DER-015",
            "DER-018",
            "DER-036",
            "DER-042",
            "DER-096",
            "DER-100",
            "DER-103",
            "DER-114",
            "DER-119",
        }
        for referral in referrals:
            if referral.derivacion_id not in pii_ids:
                continue
            redacted = anonymize(referral.text)
            for pattern in PATTERNS.values():
                self.assertIsNone(
                    re.search(pattern, redacted),
                    referral.derivacion_id,
                )

    def test_no_labeled_urgent_fallback_becomes_regular(self):
        referrals = load_referrals(REFERRALS)
        labels = load_labels(LABELS)
        text_by_id = {
            referral.derivacion_id: referral.text
            for referral in referrals
        }

        for referral_id, label in labels.items():
            if label.urgency != "Urgente":
                continue
            fallback = evaluate_fallback(text_by_id[referral_id])
            self.assertNotEqual(fallback.urgency, "Regular")

    @patch("src.challenge._embedding_provider")
    def test_batch_fallback_writes_one_row_per_referral(self, embedding_provider):
        embedding_provider.return_value = None
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "salida.csv"
            database = Path(directory) / "derivaciones.sqlite"
            exit_code = run_batch(
                REFERRALS,
                LABELS,
                database,
                output,
                "embeddinggemma-2:latest",
                "http://localhost:11434",
            )

            self.assertEqual(exit_code, 0)
            with output.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 120)
            self.assertEqual(
                list(rows[0]),
                [
                    "derivacion_id",
                    "especialidad",
                    "urgencia",
                    "explicacion",
                    "confianza",
                ],
            )


if __name__ == "__main__":
    unittest.main()
