import unittest

from src.core.classifier import (
    KNNResult,
    Neighbor,
    classify_neighbors,
    select_specialty_proposal,
)
from src.core.urgency import FallbackDecision, evaluate_fallback


class TestHybridSpecialtySelection(unittest.TestCase):
    def setUp(self):
        self.knn = KNNResult(
            specialty="Cardiología",
            top_similarity=0.93,
            neighbor_ids=("DER-001",),
            specialty_votes={"Cardiología": 5},
            requires_review=False,
            review_reason=None,
        )

    def test_resolved_keyword_takes_precedence_over_knn(self):
        keywords = FallbackDecision(
            specialty="Traumatología",
            urgency="Urgente",
            matched_rule_ids=("U-05",),
            specialty_requires_review=False,
            urgency_requires_review=True,
        )
        knn = KNNResult(
            specialty="Cardiología",
            top_similarity=0.93,
            neighbor_ids=("DER-001",),
            specialty_votes={"Cardiología": 5},
            requires_review=False,
            review_reason=None,
        )

        proposal = select_specialty_proposal(keywords, knn)

        self.assertEqual(proposal.specialty, "Traumatología")
        self.assertEqual(proposal.source, "keyword")
        self.assertFalse(proposal.requires_review)

    def test_uncertain_keyword_uses_knn_and_preserves_its_review(self):
        keywords = FallbackDecision(
            specialty="Otra",
            urgency="Preferente",
            matched_rule_ids=("P-04",),
            specialty_requires_review=True,
            urgency_requires_review=False,
        )
        knn = KNNResult(
            specialty="Gastroenterología",
            top_similarity=0.88,
            neighbor_ids=("DER-002",),
            specialty_votes={"Gastroenterología": 2, "Otra": 2, "Salud mental": 1},
            requires_review=True,
            review_reason="low_similarity",
        )

        proposal = select_specialty_proposal(keywords, knn)

        self.assertEqual(proposal.specialty, "Gastroenterología")
        self.assertEqual(proposal.source, "knn")
        self.assertTrue(proposal.requires_review)
        self.assertEqual(proposal.review_reason, "low_similarity")

    def test_similarity_threshold_changes_review_not_keyword_priority(self):
        neighbors = [
            Neighbor(str(number), "Cardiología", "Regular", 0.87)
            for number in range(5)
        ]
        strict = classify_neighbors(neighbors, threshold=0.90)
        relaxed = classify_neighbors(neighbors, threshold=0.85)
        keywords = evaluate_fallback("Dolor de rodilla.")

        self.assertEqual(strict.specialty, relaxed.specialty)
        self.assertTrue(strict.requires_review)
        self.assertFalse(relaxed.requires_review)
        self.assertEqual(
            select_specialty_proposal(keywords, strict),
            select_specialty_proposal(keywords, relaxed),
        )

    def test_additional_signals_propose_specialty_with_review(self):
        examples = (
            ("Reflujo ocasional tras las comidas.", "Gastroenterología"),
            ("Colonoscopía de tamizaje, sin síntomas.", "Gastroenterología"),
            ("Crisis de angustia frecuentes.", "Salud mental"),
            ("Evaluación por oftalmología.", "Otra"),
        )
        for text, expected in examples:
            with self.subTest(text=text):
                baseline = evaluate_fallback(text)
                proposal = select_specialty_proposal(baseline, self.knn, text)

                self.assertEqual(baseline.specialty, "Otra")
                self.assertEqual(proposal.specialty, expected)
                self.assertTrue(proposal.requires_review)
                self.assertEqual(proposal.review_reason, "additional_keyword")

    def test_negated_or_conflicting_signals_do_not_override_knn(self):
        for text in (
            "Niega reflujo.",
            "Reflujo y crisis de angustia.",
            "Consulta por miopía y reflujo.",
        ):
            with self.subTest(text=text):
                baseline = evaluate_fallback(text)
                proposal = select_specialty_proposal(baseline, self.knn, text)

                self.assertEqual(proposal.specialty, "Cardiología")
                self.assertEqual(proposal.source, "knn")


if __name__ == "__main__":
    unittest.main()
