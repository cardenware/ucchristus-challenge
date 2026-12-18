"""End-to-end and evaluation checks for the referral prototype."""

import csv
import io
import json
from contextlib import closing, redirect_stdout
from pathlib import Path
import re
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from src.config.settings import REDACTION_CONFIG, URGENCY_RULE_VERSION
from src.utils.anonymizer import AnonymizationError, _load_nlp, anonymize
from src.challenge import (
    _explanation,
    build_parser,
    initialize_index,
    process_referral,
    run_batch,
    run_evaluation,
    run_query,
    write_review_output,
)
from src.core.classifier import Neighbor
from src.core.urgency import evaluate_fallback
from src.infrastructure.loaders import load_labels, load_referrals
from src.infrastructure.ollama import ExplanationGenerationError
from src.infrastructure.sqlite_vec import ReferralVectorIndex
from src.core.preprocessing import PATTERNS


ROOT = Path(__file__).resolve().parents[1]
REFERRALS = ROOT / "06_derivaciones" / "derivaciones.csv"
LABELS = ROOT / "06_derivaciones" / "etiquetas.csv"


class TestReferralEvaluation(unittest.TestCase):
    def test_batch_default_output_is_root_output_directory(self):
        args = build_parser().parse_args(["batch"])

        self.assertEqual(args.output, ROOT / "output" / "salida.csv")
        self.assertEqual(
            args.output.with_name("revision_revisores.csv"),
            ROOT / "output" / "revision_revisores.csv",
        )

    def test_explanation_quotes_clinical_evidence_and_fallback(self):
        explanation = _explanation(
            "Derivación desde atención primaria. "
            "Psoriasis extensa que no responde al tratamiento tópico.",
            "Dermatología",
            "Revisión humana",
            fallback=True,
        )

        self.assertIn("Psoriasis extensa", explanation)
        self.assertIn("Respaldo local.", explanation)
        self.assertLessEqual(len(explanation.split()), 30)

    def test_gemma_evidence_is_included_and_word_limit_is_enforced(self):
        explanation_provider = Mock()
        explanation_provider.select_evidence.return_value = (
            "Psoriasis extensa sin respuesta al tratamiento"
        )

        explanation = _explanation(
            "Psoriasis extensa sin respuesta al tratamiento tópico.",
            "Dermatología",
            "Preferente",
            explanation_provider=explanation_provider,
        )

        self.assertIn("Gemma 4 cita:", explanation)
        self.assertIn(
            "Psoriasis extensa sin respuesta al tratamiento",
            explanation,
        )
        self.assertLessEqual(len(explanation.split()), 30)

    def test_invalid_gemma_evidence_uses_marked_local_extraction(self):
        explanation_provider = Mock(
            select_evidence=Mock(
                side_effect=ExplanationGenerationError("invalid evidence")
            )
        )

        explanation = _explanation(
            "Psoriasis extensa sin respuesta al tratamiento tópico.",
            "Dermatología",
            "Preferente",
            explanation_provider=explanation_provider,
        )

        self.assertIn("Evidencia local:", explanation)
        self.assertIn("Psoriasis extensa", explanation)
        self.assertLessEqual(len(explanation.split()), 30)

    @patch("src.challenge.anonymize")
    def test_gemma_receives_only_redacted_text(self, anonymize_mock):
        redacted_text = "Dolor torácico persistente desde ayer."
        anonymize_mock.return_value = redacted_text
        explanation_provider = Mock(
            select_evidence=Mock(
                return_value="Dolor torácico persistente"
            )
        )

        result = process_referral(
            "DER-QUERY",
            "PII original",
            {},
            None,
            None,
            explanation_provider,
        )

        anonymize_mock.assert_called_once_with("PII original")
        self.assertEqual(
            explanation_provider.select_evidence.call_args.args[0],
            redacted_text,
        )
        self.assertEqual(result["_explanation_source"], "gemma4:12b")

    def test_resolved_keyword_source_is_marked_in_explanation(self):
        provider = Mock()
        provider.embed_query.return_value = [1.0]
        index = Mock()
        index.has_active_index.return_value = True
        index.search.return_value = [
            Neighbor(
                referral_id=f"DER-{number}",
                specialty="Cardiología",
                urgency="Regular",
                similarity=0.95 - number / 1000,
            )
            for number in range(5)
        ]

        result = process_referral(
            "DER-QUERY",
            "Control anual de condición estable sin síntomas.",
            {},
            index,
            provider,
        )

        self.assertEqual(result["_specialty_source"], "keyword")
        self.assertIn("Especialidad por palabras clave.", result["explicacion"])

    @patch("src.utils.anonymizer._load_nlp")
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
    @patch("src.challenge._explanation_provider", return_value=None)
    def test_batch_fallback_writes_one_row_per_referral(
        self,
        _explanation_provider,
        embedding_provider,
    ):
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
            self.assertTrue(
                all(
                    row["explicacion"].startswith("Respaldo local.")
                    for row in rows
                )
            )
            self.assertTrue(
                all(len(row["explicacion"].split()) <= 30 for row in rows)
            )
            self.assertTrue(
                all("Evidencia local:" in row["explicacion"] for row in rows)
            )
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
            review_output = output.with_name("revision_revisores.csv")
            with review_output.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as handle:
                review_rows = list(csv.DictReader(handle))
            self.assertTrue(review_rows)
            self.assertTrue(
                all(row["requiere_revision"] == "true" for row in review_rows)
            )
            for row in review_rows:
                for suffix in ("especialidad", "urgencia", "adicional"):
                    if row[f"requiere_revision_{suffix}"] == "true":
                        self.assertTrue(row[f"codigo_motivo_{suffix}"])
                        self.assertTrue(row[f"motivo_{suffix}"])
            self.assertTrue(
                set(row["derivacion_id"] for row in review_rows)
                <= set(row["derivacion_id"] for row in rows)
            )
            review_ids = [row["derivacion_id"] for row in review_rows]
            self.assertEqual(len(review_ids), len(set(review_ids)))
            first_non_urgent = next(
                (
                    index
                    for index, row in enumerate(review_rows)
                    if row["urgencia"] != "Urgente"
                ),
                len(review_rows),
            )
            self.assertFalse(
                any(
                    row["urgencia"] == "Urgente"
                    for row in review_rows[first_non_urgent:]
                )
            )
            self.assertNotIn("texto", review_rows[0])
            with closing(sqlite3.connect(database)) as connection:
                (
                    count,
                    fallback_count,
                    review_count,
                    specialty_review_count,
                    urgency_review_count,
                    other_review_count,
                    inconsistent_review_count,
                ) = connection.execute(
                    """
                    SELECT COUNT(*), SUM(fallback), SUM(requires_review),
                           SUM(specialty_requires_review),
                           SUM(urgency_requires_review),
                           SUM(other_requires_review),
                           SUM(
                               requires_review != (
                                   specialty_requires_review
                                   OR urgency_requires_review
                                   OR other_requires_review
                               )
                           )
                    FROM diagnostics
                    """
                ).fetchone()
            self.assertEqual(count, 120)
            self.assertEqual(fallback_count, 120)
            self.assertGreater(review_count, 0)
            self.assertGreater(specialty_review_count, 0)
            self.assertGreater(urgency_review_count, 0)
            self.assertEqual(other_review_count, 0)
            self.assertEqual(inconsistent_review_count, 0)

    def test_review_output_filters_and_orders_urgent_reasons(self):
        def result(
            referral_id,
            urgency,
            requires_review,
            specialty_review,
            urgency_review,
            reason,
            rule_ids=(),
            other_review=False,
        ):
            return {
                "derivacion_id": referral_id,
                "urgencia": urgency,
                "_requires_review": requires_review,
                "_specialty_requires_review": specialty_review,
                "_urgency_requires_review": urgency_review,
                "_other_requires_review": other_review,
                "_review_reason": reason,
                "_guide_rule_ids": rule_ids,
                "_text": "correo privado persona@example.invalid",
            }

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "revision_revisores.csv"
            write_review_output(
                [
                    result(
                        "DER-REGULAR",
                        "Revisión humana",
                        True,
                        True,
                        False,
                        "specialty:low_similarity",
                    ),
                    result(
                        "DER-URGENT",
                        "Urgente",
                        True,
                        True,
                        True,
                        "specialty:tie;urgency:guide_requires_review",
                        ("U-01",),
                    ),
                    result(
                        "DER-CLEAR",
                        "Regular",
                        False,
                        False,
                        False,
                        None,
                    ),
                    result(
                        "DER-REDACTION",
                        "Revisión humana",
                        True,
                        False,
                        False,
                        "redaction_failure",
                        other_review=True,
                    ),
                ],
                output,
            )

            with output.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))

            content = output.read_text(encoding="utf-8")

        self.assertEqual(
            [row["derivacion_id"] for row in rows],
            ["DER-URGENT", "DER-REGULAR", "DER-REDACTION"],
        )
        self.assertEqual(rows[0]["urgencia"], "Urgente")
        self.assertEqual(rows[0]["requiere_revision"], "true")
        self.assertEqual(rows[0]["requiere_revision_urgencia"], "true")
        self.assertEqual(rows[0]["codigo_motivo_especialidad"], "specialty:tie")
        self.assertTrue(rows[0]["motivo_especialidad"])
        self.assertEqual(
            rows[0]["codigo_motivo_urgencia"],
            "urgency:guide_requires_review",
        )
        self.assertTrue(rows[0]["motivo_urgencia"])
        self.assertIn("La guía activó", rows[0]["motivo_urgencia"])
        self.assertEqual(rows[0]["reglas_urgencia"], "U-01")
        self.assertIn("Los casos etiquetados", rows[1]["motivo_especialidad"])
        self.assertEqual(
            rows[2]["codigo_motivo_adicional"],
            "other:redaction_failure",
        )
        self.assertIn("anonimizarse", rows[2]["motivo_adicional"])
        self.assertNotIn("persona@example.invalid", content)

    def test_review_output_rejects_unmapped_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "revision_revisores.csv"
            result = {
                "derivacion_id": "DER-UNKNOWN",
                "urgencia": "Revisión humana",
                "_requires_review": True,
                "_specialty_requires_review": True,
                "_urgency_requires_review": False,
                "_other_requires_review": False,
                "_review_reason": "specialty:new_reason",
                "_guide_rule_ids": (),
            }

            with self.assertRaisesRegex(
                ValueError,
                "No Spanish explanation configured",
            ):
                write_review_output([result], output)

            self.assertFalse(output.exists())
            self.assertFalse(output.with_name(f"{output.name}.tmp").exists())

    @patch(
        "src.challenge.write_review_output",
        side_effect=OSError("disk full"),
    )
    @patch("src.challenge._embedding_provider")
    @patch("src.challenge._explanation_provider", return_value=None)
    def test_batch_reports_review_output_write_failure(
        self,
        _explanation_provider,
        embedding_provider,
        _write_review_output_mock,
    ):
        embedding_provider.return_value = None
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "salida.csv"
            review_output = output.with_name("revision_revisores.csv")
            review_output.write_text("stale report", encoding="utf-8")
            database = Path(directory) / "derivaciones.sqlite"
            console = io.StringIO()
            with redirect_stdout(console):
                exit_code = run_batch(
                    REFERRALS,
                    LABELS,
                    database,
                    output,
                    "embeddinggemma-2:latest",
                    "http://localhost:11434",
                )

            self.assertEqual(exit_code, 1)
            self.assertIn("Batch output failed", console.getvalue())
            self.assertFalse(review_output.exists())

    @patch("src.challenge._embedding_provider")
    def test_index_rebuilds_when_source_hash_changes(self, embedding_provider):
        provider = SimpleNamespace(
            embed_documents=Mock(
                side_effect=lambda texts: [[1.0, 0.0] for _ in texts]
            )
        )
        embedding_provider.return_value = provider
        with tempfile.TemporaryDirectory() as directory:
            referrals = Path(directory) / "derivaciones.csv"
            labels = Path(directory) / "etiquetas.csv"
            database = Path(directory) / "derivaciones.sqlite"
            referrals.write_bytes(REFERRALS.read_bytes())
            labels.write_bytes(LABELS.read_bytes())

            self.assertTrue(
                initialize_index(
                    referrals,
                    labels,
                    database,
                    "test-model",
                    "http://localhost:11434",
                )
            )
            with ReferralVectorIndex(database) as index:
                metadata = dict(
                    index.connection.execute(
                        "SELECT key, value FROM index_metadata"
                    ).fetchall()
                )
            self.assertEqual(metadata["redaction_config"], REDACTION_CONFIG)
            self.assertEqual(
                metadata["urgency_rule_version"],
                URGENCY_RULE_VERSION,
            )
            self.assertFalse(
                initialize_index(
                    referrals,
                    labels,
                    database,
                    "test-model",
                    "http://localhost:11434",
                )
            )
            labels.write_bytes(labels.read_bytes() + b"\n")
            self.assertTrue(
                initialize_index(
                    referrals,
                    labels,
                    database,
                    "test-model",
                    "http://localhost:11434",
                )
            )
            with ReferralVectorIndex(database) as index:
                index.connection.execute("DROP TABLE referral_vectors")
                index.connection.commit()
            self.assertTrue(
                initialize_index(
                    referrals,
                    labels,
                    database,
                    "test-model",
                    "http://localhost:11434",
                )
            )
            self.assertEqual(provider.embed_documents.call_count, 3)

    @patch("src.challenge._embedding_provider")
    @patch("src.challenge._explanation_provider", return_value=None)
    def test_pii_is_redacted_before_embedding_output_and_storage(
        self,
        explanation_provider,
        embedding_provider,
    ):
        selector = Mock(
            side_effect=lambda text: " ".join(text.split()[:8])
        )
        explanation_provider.return_value = SimpleNamespace(
            select_evidence=selector
        )
        provider = SimpleNamespace(
            embed_documents=Mock(
                side_effect=lambda texts: [[1.0, 0.0] for _ in texts]
            ),
            embed_query=Mock(return_value=[1.0, 0.0]),
        )
        embedding_provider.return_value = provider
        referrals = load_referrals(REFERRALS)
        pii_by_id = {
            referral.derivacion_id: {
                match.group(0)
                for pattern in PATTERNS.values()
                for match in re.finditer(pattern, referral.text)
            }
            for referral in referrals
        }
        nlp = _load_nlp()
        for referral in referrals:
            if referral.derivacion_id not in {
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
            }:
                continue
            pii_by_id[referral.derivacion_id].update(
                entity.text
                for entity in nlp(referral.text).ents
                if entity.label_ == "PER"
            )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "salida.csv"
            database = Path(directory) / "derivaciones.sqlite"
            run_batch(
                REFERRALS,
                LABELS,
                database,
                output,
                "test-model",
                "http://localhost:11434",
            )

            embedded_documents = provider.embed_documents.call_args.args[0]
            embedded_queries = [
                call.args[0] for call in provider.embed_query.call_args_list
            ]
            label_ids = sorted(load_labels(LABELS))
            embedded_by_id = dict(zip(label_ids, embedded_documents, strict=True))
            query_by_id = dict(
                zip(
                    (referral.derivacion_id for referral in referrals),
                    embedded_queries,
                    strict=True,
                )
            )
            with output.open("r", encoding="utf-8", newline="") as handle:
                output_by_id = {
                    row["derivacion_id"]: row for row in csv.DictReader(handle)
                }
            self.assertEqual(selector.call_count, len(referrals))
            self.assertTrue(
                all(
                    "Gemma 4 cita:" in row["explicacion"]
                    for row in output_by_id.values()
                )
            )
            for referral_id, values in pii_by_id.items():
                for value in values:
                    self.assertNotIn(value, query_by_id[referral_id])
                    self.assertNotIn(value, output_by_id[referral_id]["explicacion"])
                    if referral_id in embedded_by_id:
                        self.assertNotIn(value, embedded_by_id[referral_id])
            contact_values = {
                value
                for values in pii_by_id.values()
                for value in values
                if any(
                    value == match.group(0)
                    for referral in referrals
                    for pattern in PATTERNS.values()
                    for match in re.finditer(pattern, referral.text)
                )
            }
            for call in selector.call_args_list:
                for value in contact_values:
                    self.assertNotIn(value, call.args[0])
            persisted = output.read_text(encoding="utf-8")
            persisted += output.with_name(
                "revision_revisores.csv"
            ).read_text(encoding="utf-8")
            persisted += database.read_bytes().decode(
                "latin-1",
                errors="ignore",
            )
            for value in contact_values:
                self.assertNotIn(value, persisted)

    @patch("src.challenge._embedding_provider")
    @patch("src.challenge._explanation_provider", return_value=None)
    def test_query_marks_fallback_in_its_response(
        self,
        _explanation_provider,
        embedding_provider,
    ):
        embedding_provider.return_value = None
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            database = Path(directory) / "derivaciones.sqlite"
            with redirect_stdout(output):
                run_query(
                    "Control anual sin síntomas.",
                    "DER-QUERY",
                    REFERRALS,
                    LABELS,
                    database,
                    "embeddinggemma-2:latest",
                    "http://localhost:11434",
                )
            result = json.loads(output.getvalue())
            with closing(sqlite3.connect(database)) as connection:
                source = connection.execute(
                    "SELECT specialty_source FROM diagnostics "
                    "WHERE referral_id = 'DER-QUERY'"
                ).fetchone()[0]

        self.assertTrue(result["mecanismo_respaldo"])
        self.assertEqual(result["fuente_especialidad"], "fallback")
        self.assertEqual(source, "fallback")
        self.assertIn("Respaldo local.", result["explicacion"])
        self.assertEqual(result["fuente_explicacion"], "extraccion_local")
        self.assertIn("requiere_revision", result)
        self.assertIn("requiere_revision_especialidad", result)
        self.assertIn("requiere_revision_urgencia", result)
        self.assertIn("requiere_revision_adicional", result)
        self.assertFalse(result["requiere_revision"])
        self.assertFalse(result["requiere_revision_especialidad"])
        self.assertFalse(result["requiere_revision_urgencia"])

    @patch("src.challenge._embedding_provider", return_value=None)
    @patch("src.challenge._explanation_provider")
    def test_query_uses_gemma_evidence_in_its_response(
        self,
        explanation_provider,
        _embedding_provider,
    ):
        selector = Mock(return_value="Dolor torácico persistente")
        explanation_provider.return_value = SimpleNamespace(
            select_evidence=selector
        )
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            database = Path(directory) / "derivaciones.sqlite"
            with redirect_stdout(output):
                run_query(
                    "Dolor torácico persistente desde ayer.",
                    "DER-QUERY",
                    REFERRALS,
                    LABELS,
                    database,
                    "embeddinggemma-2:latest",
                    "http://localhost:11434",
                )

        result = json.loads(output.getvalue())
        self.assertEqual(result["fuente_explicacion"], "gemma4:12b")
        self.assertIn("Dolor torácico persistente", result["explicacion"])
        self.assertLessEqual(len(result["explicacion"].split()), 30)

    @patch("src.challenge.anonymize", side_effect=AnonymizationError("failed"))
    @patch("src.challenge._embedding_provider", return_value=None)
    @patch("src.challenge._explanation_provider", return_value=None)
    def test_anonymization_failure_is_recorded_as_other_review(
        self,
        _explanation_provider,
        _embedding_provider,
        _anonymize,
    ):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "derivaciones.sqlite"
            output = io.StringIO()
            with redirect_stdout(output):
                run_query(
                    "Texto con datos no anonimizable.",
                    "DER-QUERY",
                    REFERRALS,
                    LABELS,
                    database,
                    "embeddinggemma-2:latest",
                    "http://localhost:11434",
                )
            result = json.loads(output.getvalue())
            with closing(sqlite3.connect(database)) as connection:
                flags = connection.execute(
                    """
                    SELECT requires_review, specialty_requires_review,
                           urgency_requires_review, other_requires_review
                    FROM diagnostics WHERE referral_id = 'DER-QUERY'
                    """
                ).fetchone()

        self.assertTrue(result["requiere_revision"])
        self.assertEqual(result["fuente_explicacion"], "unavailable")
        self.assertEqual(flags, (1, 0, 0, 1))

    @patch("src.challenge._embedding_provider")
    def test_evaluation_reports_confusion_and_automatic_coverage(
        self,
        embedding_provider,
    ):
        embedding_provider.return_value = None
        output = io.StringIO()
        audit_cases = []
        with tempfile.TemporaryDirectory() as directory:
            with redirect_stdout(output):
                run_evaluation(
                    REFERRALS,
                    LABELS,
                    Path(directory) / "derivaciones.sqlite",
                    "embeddinggemma-2:latest",
                    "http://localhost:11434",
                    audit_cases,
                )
        result = json.loads(output.getvalue())

        self.assertEqual(result["evaluated"], 40)
        self.assertEqual(len(audit_cases), 40)
        self.assertTrue(
            all(
                "texto" not in case
                and "urgency_rule_ids" in case
                and "component_urgency_review_reason" in case
                for case in audit_cases
            )
        )
        self.assertEqual(result["component_mode"], "keyword_fallback")
        self.assertIn("component_confusion", result)
        self.assertIn("hybrid_confusion", result)
        self.assertIn("specialty", result["component_confusion"])
        self.assertIn("urgency", result["component_confusion"])
        self.assertEqual(
            sum(sum(row.values()) for row in result["component_confusion"]["specialty"].values()),
            40,
        )
        self.assertEqual(
            result["component_review_count"],
            result["baseline_review_count"],
        )
        self.assertEqual(
            result["component_coverage"],
            result["baseline_coverage"],
        )
        self.assertEqual(
            result["hybrid_specialty_accuracy"],
            result["baseline_specialty_accuracy"],
        )
        self.assertEqual(
            result["hybrid_coverage"],
            result["baseline_coverage"],
        )
        self.assertTrue(
            all(
                "hybrid_specialty" in case
                and "hybrid_specialty_source" in case
                for case in audit_cases
            )
        )


if __name__ == "__main__":
    unittest.main()
