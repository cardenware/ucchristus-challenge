import unittest

from src.core.urgency import (
    combine_guide_and_semantic,
    evaluate_fallback,
    evaluate_urgency,
    fallback_specialty,
)


class TestUrgencyRules(unittest.TestCase):
    def test_negated_chest_pain_is_not_urgent(self):
        decision = evaluate_urgency(
            "Sin dolor de pecho ni falta de aire; control de rutina."
        )

        self.assertNotEqual(decision.urgency, "Urgente")

    def test_chest_pain_with_associated_symptom_is_urgent(self):
        decision = evaluate_urgency(
            "Dolor de pecho opresivo con falta de aire."
        )

        self.assertEqual(decision.urgency, "Urgente")
        self.assertIn("U-01", decision.matched_rule_ids)
        self.assertTrue(decision.requires_review)

    def test_gi_bleeding_is_urgent(self):
        decision = evaluate_urgency("Vómitos con sangre desde anoche.")

        self.assertEqual(decision.urgency, "Urgente")
        self.assertIn("U-03", decision.matched_rule_ids)

    def test_black_stools_are_treated_as_digestive_bleeding(self):
        decision = evaluate_urgency(
            "Deposiciones negras y mareos desde hace dos días."
        )

        self.assertEqual(decision.urgency, "Urgente")
        self.assertIn("U-03", decision.matched_rule_ids)

    def test_preferent_guide_with_regular_semantics_stays_preferent(self):
        guide = evaluate_urgency(
            "Dificultad progresiva para tragar desde hace seis semanas."
        )
        result, requires_review = combine_guide_and_semantic(
            guide,
            "Regular",
        )

        self.assertEqual(result, "Preferente")

    def test_regular_guide_with_urgent_semantics_requires_review(self):
        guide = evaluate_urgency(
            "Control anual de condición estable."
        )
        result, requires_review = combine_guide_and_semantic(
            guide,
            "Urgente",
        )

        self.assertEqual(result, "Revisión humana")
        self.assertTrue(requires_review)


class TestFallback(unittest.TestCase):
    def test_urgent_fallback_has_urgency_and_specialty(self):
        decision = evaluate_fallback(
            "Fractura expuesta de rodilla con dolor intenso."
        )

        self.assertEqual(decision.urgency, "Urgente")
        self.assertEqual(decision.specialty, "Traumatología")
        self.assertTrue(decision.requires_review)
        self.assertFalse(decision.specialty_requires_review)
        self.assertTrue(decision.urgency_requires_review)

    def test_clear_routine_text_has_regular_fallback(self):
        decision = evaluate_fallback(
            "Control anual de condición estable sin síntomas."
        )

        self.assertEqual(decision.urgency, "Regular")

    def test_ambiguous_fallback_specialty_requires_review(self):
        decision = evaluate_fallback(
            "Dolor de pecho y dificultad progresiva para tragar."
        )

        self.assertEqual(decision.specialty, "Otra")
        self.assertTrue(decision.requires_review)
        self.assertTrue(decision.specialty_requires_review)
        self.assertFalse(decision.urgency_requires_review)

    def test_multiple_specialty_keywords_require_review(self):
        specialty = fallback_specialty(
            "Dolor de pecho y dificultad progresiva para tragar."
        )

        self.assertEqual(specialty, "Revisión humana")

    def test_negated_chest_keyword_does_not_select_cardiology(self):
        specialty = fallback_specialty(
            "Sin dolor de pecho; control de rutina."
        )

        self.assertEqual(specialty, "Otra")

    def test_bocio_is_other_before_gastroenterology_keyword(self):
        specialty = fallback_specialty(
            "Bocio que creció con dificultad leve para tragar; derivar a endocrinología."
        )

        self.assertEqual(specialty, "Otra")

    def test_negated_bocio_does_not_force_other_specialty(self):
        specialty = fallback_specialty(
            "Se descarta bocio; dificultad leve para tragar."
        )

        self.assertEqual(specialty, "Gastroenterología")