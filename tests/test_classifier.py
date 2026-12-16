import unittest

from src.core.classifier import KNNResult, select_specialty_proposal
from src.core.urgency import FallbackDecision


class TestHybridSpecialtySelection(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
