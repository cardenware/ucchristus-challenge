"""Terminal application for the fictitious medical-referral prototype."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.anonymizer import AnonymizationError, anonymize
from src.core.classifier import classify_neighbors, select_specialty_proposal
from src.core.urgency import (
    ALLOWED_SPECIALTIES,
    FallbackDecision,
    SPECIALTY_KEYWORDS,
    combine_guide_and_semantic,
    evaluate_fallback,
    evaluate_urgency,
)
from src.infrastructure.loaders import load_labels, load_referrals
from src.infrastructure.ollama import (
    ExplanationGenerationError,
    ExplanationProvider,
    OllamaUnavailableError,
    create_embeddings,
    create_explanation_provider,
    ollama_fallback,
)
from src.infrastructure.sqlite_vec import ReferralVectorIndex, VectorIndexError


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REFERRALS = ROOT / "06_derivaciones" / "derivaciones.csv"
DEFAULT_LABELS = ROOT / "06_derivaciones" / "etiquetas.csv"
DEFAULT_OUTPUT = ROOT / "output" / "salida.csv"
REVIEW_OUTPUT_NAME = "revision_revisores.csv"
DEFAULT_DATABASE = ROOT / "derivaciones.sqlite"

REVIEW_OUTPUT_FIELDS = [
    "derivacion_id",
    "urgencia",
    "requiere_revision",
    "requiere_revision_especialidad",
    "codigo_motivo_especialidad",
    "motivo_especialidad",
    "requiere_revision_urgencia",
    "codigo_motivo_urgencia",
    "motivo_urgencia",
    "requiere_revision_adicional",
    "codigo_motivo_adicional",
    "motivo_adicional",
    "reglas_urgencia",
]

REVIEW_REASON_EXPLANATIONS = {
    "specialty:low_similarity": (
        "Los casos etiquetados más similares no son suficientemente "
        "cercanos; confirme la especialidad propuesta."
    ),
    "specialty:no_clear_specialty_majority": (
        "Los casos similares no coinciden en una mayoría suficiente; "
        "confirme la especialidad propuesta."
    ),
    "specialty:tie": (
        "Hay un empate entre las especialidades sugeridas; confirme "
        "manualmente la especialidad."
    ),
    "specialty:fallback_ambiguous": (
        "Las reglas locales no determinaron claramente la especialidad; "
        "confirme la propuesta."
    ),
    "urgency:guide_requires_review": (
        "La guía de urgencia requiere una revisión humana para confirmar "
        "la prioridad propuesta."
    ),
    "other:redaction_failure": (
        "El texto no pudo anonimizarse con seguridad; revise el caso por "
        "un canal protegido."
    ),
}


def _source_hash(referral_path: Path, label_path: Path) -> str:
    """Hash the challenge source files and redaction/config identity."""
    digest = hashlib.sha256()
    for path in (referral_path, label_path):
        digest.update(path.read_bytes())
    digest.update(b"es_core_news_lg|regex-v2|urgency-v2")
    return digest.hexdigest()


def _embedding_provider(model: str, base_url: str):
    try:
        return create_embeddings(model=model, base_url=base_url)
    except OllamaUnavailableError:
        return None


def _explanation_provider(base_url: str) -> ExplanationProvider | None:
    try:
        return create_explanation_provider(base_url=base_url)
    except OllamaUnavailableError:
        return None


def _build_redacted_label_text(
    referral_path: Path,
    labels: dict[str, object],
) -> dict[str, str]:
    referrals = load_referrals(referral_path)
    return {
        referral.derivacion_id: anonymize(referral.text)
        for referral in referrals
        if referral.derivacion_id in labels
    }


def initialize_index(
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    model: str,
    base_url: str,
) -> bool:
    """Create or replace the 40-row vector index when embeddings are available.

    :returns: True if an embedding index was initialized, otherwise False.
    """
    labels = load_labels(label_path)
    source_hash = _source_hash(referral_path, label_path)
    redaction_config = "es_core_news_lg|regex-v2"
    urgency_rule_version = "urgency-v2"
    provider = _embedding_provider(model, base_url)
    if provider is None:
        raise OllamaUnavailableError(
            "Ollama is unavailable; the fallback does not require an index."
        )

    with ReferralVectorIndex(database_path) as index:
        if index.metadata_matches(
            model_name=model,
            source_hash=source_hash,
            redaction_config=redaction_config,
            urgency_rule_version=urgency_rule_version,
            expected_rows=len(labels),
        ):
            return False

    label_text = _build_redacted_label_text(referral_path, labels)
    vectors = provider.embed_documents(
        [label_text[referral_id] for referral_id in sorted(labels)]
    )
    vector_by_id = {
        referral_id: vector
        for referral_id, vector in zip(
            sorted(labels),
            vectors,
            strict=True,
        )
    }
    with ReferralVectorIndex(database_path) as index:
        index.initialize_vectors(
            labels=labels,
            vectors=vector_by_id,
            model_name=model,
            source_hash=source_hash,
            redaction_config=redaction_config,
            urgency_rule_version=urgency_rule_version,
        )
    return True


def _local_explanation_evidence(
    redacted_text: str,
    specialty: str,
) -> str:
    clauses = [
        clause.strip()
        for clause in re.split(r"[.;\n]+", redacted_text)
        if clause.strip()
    ]
    boilerplate = (
        "derivación desde atención primaria",
        "se conversó con la persona y acepta",
        "se entregaron indicaciones generales",
        "se explicó el motivo de la derivación",
        "se adjuntan los exámenes de laboratorio",
        "toma sus medicamentos habituales",
        "asiste a sus controles",
        "cuenta con red de apoyo familiar",
        "puede asistir a una cita",
        "vive con su familia",
        "trabaja en jornada completa",
        "se registran peso y talla",
        "derivación emitida por el equipo",
        "la persona prefiere ser contactada",
        "paciente en control en el centro",
    )
    specialty_terms = SPECIALTY_KEYWORDS.get(specialty, ())
    evidence = next(
        (
            clause
            for clause in clauses
            if any(term in clause.casefold() for term in specialty_terms)
        ),
        None,
    )
    if evidence is None:
        evidence = next(
            (
                clause
                for clause in clauses
                if not any(
                    phrase in clause.casefold()
                    for phrase in boilerplate
                )
            ),
            clauses[0] if clauses else "",
        )
    return " ".join(evidence.split()[:12]).strip(" ,.;:")


def _build_explanation(
    redacted_text: str,
    specialty: str,
    urgency: str,
    fallback: bool = False,
    specialty_source: str = "knn",
    explanation_provider: ExplanationProvider | None = None,
) -> tuple[str, str]:
    """Build a bounded explanation using a verifiable excerpt."""
    evidence = _local_explanation_evidence(redacted_text, specialty)
    if not evidence:
        raise ValueError("Cannot explain a referral without source evidence.")

    evidence_source = "extraccion_local"
    if explanation_provider is not None:
        try:
            selected = explanation_provider.select_evidence(redacted_text)
            normalized = (
                " ".join(selected.split())
                if isinstance(selected, str)
                else ""
            )
            if (
                normalized
                and normalized in redacted_text
                and len(normalized.split()) <= 12
            ):
                evidence = normalized.strip(" ,.;:")
                evidence_source = "gemma4:12b"
        except ExplanationGenerationError:
            pass

    fallback_note = "Respaldo local. " if fallback else ""
    source_note = (
        "Especialidad por palabras clave. "
        if specialty_source == "keyword"
        else ""
    )
    evidence_note = (
        "Gemma 4 cita: "
        if evidence_source == "gemma4:12b"
        else "Evidencia local: "
    )
    explanation = (
        f"{fallback_note}{source_note}{evidence_note}{evidence}. "
        f"Propuesta {specialty}, prioridad {urgency}."
    )
    if len(explanation.split()) > 30:
        raise ValueError("Explanation exceeds 30 words.")
    return explanation, evidence_source


def _explanation(
    redacted_text: str,
    specialty: str,
    urgency: str,
    fallback: bool = False,
    specialty_source: str = "knn",
    explanation_provider: ExplanationProvider | None = None,
) -> str:
    """Create a short explanation quoting a relevant redacted detail."""
    explanation, _ = _build_explanation(
        redacted_text,
        specialty,
        urgency,
        fallback,
        specialty_source,
        explanation_provider,
    )
    return explanation


def _fallback_review_reason(fallback: FallbackDecision) -> str | None:
    reasons = []
    if fallback.specialty_requires_review:
        reasons.append("specialty:fallback_ambiguous")
    if fallback.urgency_requires_review:
        reasons.append("urgency:guide_requires_review")
    return ";".join(reasons) or None


def process_referral(
    referral_id: str,
    text: str,
    labels: dict[str, object],
    index: ReferralVectorIndex | None,
    provider,
    explanation_provider: ExplanationProvider | None = None,
) -> dict[str, object]:
    """Process one referral through redaction, KNN, guide, and fallback."""
    try:
        redacted = anonymize(text)
    except AnonymizationError:
        return {
            "derivacion_id": referral_id,
            "especialidad": "Otra",
            "urgencia": "Revisión humana",
            "explicacion": "Texto no pudo ser anonimizado con seguridad.",
            "confianza": 0.0,
            "_knn_specialty": "Otra",
            "_specialty_source": "none",
            "_fallback": False,
            "_review_reason": "redaction_failure",
            "_requires_review": True,
            "_specialty_requires_review": False,
            "_urgency_requires_review": False,
            "_other_requires_review": True,
            "_explanation_source": "unavailable",
            "_guide_rule_ids": (),
            "_negated_signals": (),
            "_neighbor_ids": (),
        }

    guide = evaluate_urgency(redacted)
    knn_specialty = "Revisión humana"
    top_similarity = 0.0
    neighbor_ids: tuple[str, ...] = ()
    specialty_votes: dict[str, int] = {}

    try:
        if provider is not None and index is not None and index.has_active_index():
            query_vector = provider.embed_query(redacted)
            neighbors = index.search(query_vector)
            knn_result = classify_neighbors(neighbors)
            keyword_decision = evaluate_fallback(redacted)
            specialty_proposal = select_specialty_proposal(
                keyword_decision,
                knn_result,
            )
            knn_specialty = knn_result.specialty
            final_specialty = specialty_proposal.specialty
            specialty_review = specialty_proposal.requires_review
            specialty_source = specialty_proposal.source
            top_similarity = knn_result.top_similarity
            neighbor_ids = knn_result.neighbor_ids
            specialty_votes = knn_result.specialty_votes
        else:
            fallback = ollama_fallback(redacted)
            final_specialty = (
                fallback.specialty
                if fallback.specialty in ALLOWED_SPECIALTIES
                else "Otra"
            )
            knn_specialty = final_specialty
            specialty_review = fallback.specialty_requires_review
            specialty_source = "fallback"
            final_urgency = fallback.urgency
            review_reason = _fallback_review_reason(fallback)
            if fallback.requires_review and final_urgency != "Urgente":
                final_urgency = "Revisión humana"
            explanation, explanation_source = _build_explanation(
                redacted,
                final_specialty,
                final_urgency,
                fallback=True,
                specialty_source=specialty_source,
                explanation_provider=explanation_provider,
            )
            return {
                "derivacion_id": referral_id,
                "especialidad": final_specialty,
                "urgencia": final_urgency,
                "explicacion": explanation,
                "confianza": 0.0,
                "_knn_specialty": final_specialty,
                "_specialty_source": specialty_source,
                "_explanation_source": explanation_source,
                "_fallback": True,
                "_review_reason": review_reason,
                "_requires_review": fallback.requires_review,
                "_specialty_requires_review": (
                    fallback.specialty_requires_review
                ),
                "_urgency_requires_review": (
                    fallback.urgency_requires_review
                ),
                "_other_requires_review": False,
                "_guide_rule_ids": guide.matched_rule_ids,
                "_negated_signals": guide.negated_signals,
                "_neighbor_ids": (),
            }
    except (
        OllamaUnavailableError,
        VectorIndexError,
        TimeoutError,
        ConnectionError,
        ValueError,
    ):
        fallback = ollama_fallback(redacted)
        final_specialty = (
            fallback.specialty
            if fallback.specialty in ALLOWED_SPECIALTIES
            else "Otra"
        )
        knn_specialty = final_specialty
        specialty_review = fallback.specialty_requires_review
        specialty_source = "fallback"
        final_urgency = fallback.urgency
        if fallback.requires_review and final_urgency != "Urgente":
            final_urgency = "Revisión humana"
        explanation, explanation_source = _build_explanation(
            redacted,
            final_specialty,
            final_urgency,
            fallback=True,
            specialty_source=specialty_source,
            explanation_provider=explanation_provider,
        )
        return {
            "derivacion_id": referral_id,
            "especialidad": final_specialty,
            "urgencia": final_urgency,
            "explicacion": explanation,
            "confianza": 0.0,
            "_knn_specialty": final_specialty,
            "_specialty_source": specialty_source,
            "_explanation_source": explanation_source,
            "_fallback": True,
            "_review_reason": _fallback_review_reason(fallback),
            "_requires_review": fallback.requires_review,
            "_specialty_requires_review": (
                fallback.specialty_requires_review
            ),
            "_urgency_requires_review": fallback.urgency_requires_review,
            "_other_requires_review": False,
            "_guide_rule_ids": guide.matched_rule_ids,
            "_negated_signals": guide.negated_signals,
            "_neighbor_ids": (),
        }

    final_urgency, urgency_review = combine_guide_and_semantic(
        guide,
        None,
    )

    urgency_review = urgency_review or guide.requires_review
    requires_review = specialty_review or urgency_review
    review_reasons = []
    if specialty_review:
        review_reasons.append(
            f"specialty:{specialty_proposal.review_reason or 'uncertain'}"
        )
    if urgency_review:
        review_reasons.append("urgency:guide_requires_review")
    review_reason = ";".join(review_reasons) or None
    if requires_review and final_urgency not in {"Urgente", "Revisión humana"}:
        final_urgency = "Revisión humana"

    explanation, explanation_source = _build_explanation(
        redacted,
        final_specialty,
        final_urgency,
        specialty_source=specialty_source,
        explanation_provider=explanation_provider,
    )
    return {
        "derivacion_id": referral_id,
        "especialidad": final_specialty,
        "urgencia": final_urgency,
        "explicacion": explanation,
        "confianza": top_similarity,
        "_knn_specialty": knn_specialty,
        "_specialty_source": specialty_source,
        "_explanation_source": explanation_source,
        "_fallback": False,
        "_review_reason": review_reason,
        "_requires_review": requires_review,
        "_specialty_requires_review": specialty_review,
        "_urgency_requires_review": urgency_review,
        "_other_requires_review": False,
        "_guide_rule_ids": guide.matched_rule_ids,
        "_negated_signals": guide.negated_signals,
        "_neighbor_ids": neighbor_ids,
        "_specialty_votes": specialty_votes,
    }


def write_output(results: Iterable[dict[str, object]], output_path: Path) -> None:
    """Write a validated batch CSV atomically."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(f"{output_path.name}.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "derivacion_id",
                    "especialidad",
                    "urgencia",
                    "explicacion",
                    "confianza",
                ],
            )
            writer.writeheader()
            for result in results:
                explanation = str(result["explicacion"])
                if len(explanation.split()) > 30:
                    raise ValueError("Explanation exceeds 30 words.")
                writer.writerow(
                    {
                        field: result[field]
                        for field in writer.fieldnames
                    }
                )
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _review_reason_dimension(reason: str) -> tuple[str, str]:
    if reason == "redaction_failure":
        return "other", f"other:{reason}"
    dimension, separator, code = reason.partition(":")
    if not separator or dimension not in {"specialty", "urgency"} or not code:
        raise ValueError(f"Unknown review reason code: {reason}")
    return dimension, f"{dimension}:{code}"


def _review_explanation(
    code: str,
    result: dict[str, object],
) -> str:
    explanation = REVIEW_REASON_EXPLANATIONS.get(code)
    if explanation is None:
        raise ValueError(f"No Spanish explanation configured for {code}.")

    if code == "urgency:guide_requires_review":
        rule_ids = tuple(result.get("_guide_rule_ids", ()))
        urgency = result["urgencia"]
        if urgency == "Urgente":
            explanation = (
                "La guía activó una regla urgente; confirme la prioridad "
                "propuesta."
            )
        elif not rule_ids:
            explanation = (
                "La guía no encontró una regla concluyente; confirme "
                "manualmente la prioridad."
            )
        elif len({str(rule_id)[0] for rule_id in rule_ids}) > 1:
            explanation = (
                "La guía activó reglas de distintas prioridades; resuelva "
                "la discrepancia manualmente."
            )
    return explanation


def _review_output_rows(
    results: Iterable[dict[str, object]],
) -> list[dict[str, object]]:
    rows = []
    for result in results:
        flags = {
            "specialty": bool(result["_specialty_requires_review"]),
            "urgency": bool(result["_urgency_requires_review"]),
            "other": bool(result["_other_requires_review"]),
        }
        requires_review = bool(result["_requires_review"])
        raw_reasons = str(result.get("_review_reason") or "")
        if requires_review != any(flags.values()):
            raise ValueError("Overall review flag does not match its dimensions.")
        if not requires_review:
            if raw_reasons:
                raise ValueError("Review reason exists without review flags.")
            continue

        reasons: dict[str, tuple[str, str]] = {}
        for raw_reason in filter(None, raw_reasons.split(";")):
            dimension, code = _review_reason_dimension(raw_reason)
            if dimension in reasons:
                raise ValueError(
                    f"Multiple review reason codes for {dimension}."
                )
            reasons[dimension] = (
                code,
                _review_explanation(code, result),
            )

        for dimension, requires_review in flags.items():
            if requires_review != (dimension in reasons):
                raise ValueError(
                    f"Review flag and reason do not match for {dimension}."
                )

        row: dict[str, object] = {
            "derivacion_id": result["derivacion_id"],
            "urgencia": result["urgencia"],
            "requiere_revision": "true",
            "requiere_revision_especialidad": str(flags["specialty"]).lower(),
            "requiere_revision_urgencia": str(flags["urgency"]).lower(),
            "requiere_revision_adicional": str(flags["other"]).lower(),
            "reglas_urgencia": ";".join(
                str(rule_id) for rule_id in result.get("_guide_rule_ids", ())
            ),
        }
        suffixes = {
            "specialty": "especialidad",
            "urgency": "urgencia",
            "other": "adicional",
        }
        for dimension, suffix in suffixes.items():
            code, explanation = reasons.get(dimension, ("", ""))
            row[f"codigo_motivo_{suffix}"] = code
            row[f"motivo_{suffix}"] = explanation
        rows.append(row)

    return sorted(rows, key=lambda row: row["urgencia"] != "Urgente")


def write_review_output(
    results: Iterable[dict[str, object]],
    output_path: Path,
) -> None:
    """Write the privacy-safe batch review CSV atomically."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(f"{output_path.name}.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=REVIEW_OUTPUT_FIELDS,
            )
            writer.writeheader()
            writer.writerows(_review_output_rows(results))
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _diagnostic_values(result: dict[str, object]) -> dict[str, object]:
    """Convert an internal result to the privacy-safe SQLite schema."""
    return {
        "referral_id": result["derivacion_id"],
        "knn_specialty": result["_knn_specialty"],
        "top_similarity": result["confianza"],
        "neighbor_ids": json.dumps(
            list(result.get("_neighbor_ids", ())),
            ensure_ascii=False,
        ),
        "specialty_votes": json.dumps(
            result.get("_specialty_votes", {}),
            ensure_ascii=False,
        ),
        "urgency_rule_ids": json.dumps(
            list(result.get("_guide_rule_ids", ())),
            ensure_ascii=False,
        ),
        "negated_signals": json.dumps(
            list(result.get("_negated_signals", ())),
            ensure_ascii=False,
        ),
        "fallback": result["_fallback"],
        "requires_review": result["_requires_review"],
        "specialty_source": result["_specialty_source"],
        "specialty_requires_review": result[
            "_specialty_requires_review"
        ],
        "urgency_requires_review": result["_urgency_requires_review"],
        "other_requires_review": result["_other_requires_review"],
        "review_reason": result["_review_reason"],
        "final_specialty": result["especialidad"],
        "final_urgency": result["urgencia"],
    }


def run_batch(
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    output_path: Path,
    model: str,
    base_url: str,
) -> int:
    """Process all referrals and write both batch CSV outputs."""
    review_output_path = output_path.with_name(REVIEW_OUTPUT_NAME)
    if output_path.resolve() == review_output_path.resolve():
        print("Batch and review output paths must be different.")
        return 2

    referrals = load_referrals(referral_path)
    labels = load_labels(label_path)
    provider = _embedding_provider(model, base_url)
    explanation_provider = _explanation_provider(base_url)
    if provider is not None:
        try:
            initialize_index(
                referral_path,
                label_path,
                database_path,
                model,
                base_url,
            )
        except (OllamaUnavailableError, VectorIndexError, ValueError):
            provider = None

    try:
        index: ReferralVectorIndex | None = ReferralVectorIndex(database_path)
    except VectorIndexError:
        index = None

    try:
        review_output_path.unlink(missing_ok=True)
    except OSError as exc:
        print(f"Could not clear the previous review output: {exc}")
        if index is not None:
            index.close()
        return 1

    results = []
    active_index = index
    for referral in referrals:
        result = process_referral(
            referral.derivacion_id,
            referral.text,
            labels,
            active_index,
            provider,
            explanation_provider,
        )
        results.append(result)
        if active_index is not None:
            active_index.write_diagnostic(_diagnostic_values(result))
    if active_index is not None:
        active_index.close()
    try:
        write_output(results, output_path)
        write_review_output(results, review_output_path)
    except (OSError, ValueError) as exc:
        print(f"Batch output failed: {exc}")
        return 1
    return 0


def run_query(
    text: str,
    referral_id: str,
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    model: str,
    base_url: str,
) -> int:
    """Process one terminal referral and print a JSON result."""
    labels = load_labels(label_path)
    provider = _embedding_provider(model, base_url)
    explanation_provider = _explanation_provider(base_url)
    if provider is not None:
        try:
            initialize_index(
                referral_path,
                label_path,
                database_path,
                model,
                base_url,
            )
        except (OllamaUnavailableError, VectorIndexError, ValueError):
            provider = None
    try:
        index: ReferralVectorIndex | None = ReferralVectorIndex(database_path)
    except VectorIndexError:
        index = None
    result = process_referral(
        referral_id,
        text,
        labels,
        index,
        provider,
        explanation_provider,
    )
    print(
        json.dumps(
            {
                "derivacion_id": result["derivacion_id"],
                "especialidad": result["especialidad"],
                "urgencia": result["urgencia"],
                "explicacion": result["explicacion"],
                "confianza": result["confianza"],
                "mecanismo_respaldo": result["_fallback"],
                "fuente_especialidad": result["_specialty_source"],
                "fuente_explicacion": result["_explanation_source"],
                "requiere_revision": result["_requires_review"],
                "requiere_revision_especialidad": result[
                    "_specialty_requires_review"
                ],
                "requiere_revision_urgencia": result[
                    "_urgency_requires_review"
                ],
                "requiere_revision_adicional": result[
                    "_other_requires_review"
                ],
                "reglas_urgencia": list(result["_guide_rule_ids"]),
                "motivo_revision": result["_review_reason"],
            },
            ensure_ascii=False,
            indent=4
        )
    )
    if index is not None:
        index.write_diagnostic(
            _diagnostic_values(result)
        )
        index.close()
    return 0


def run_evaluation(
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    model: str,
    base_url: str,
    audit_cases: list[dict[str, object]] | None = None,
) -> int:
    """Run leave-one-out evaluation on labeled referrals.

    :param audit_cases: Optional sink for per-referral audit data. It contains
        IDs, labels, rule IDs, and review flags, never referral text.
    """
    referrals = load_referrals(referral_path)
    labels = load_labels(label_path)
    provider = _embedding_provider(model, base_url)
    if provider is not None:
        try:
            initialize_index(
                referral_path,
                label_path,
                database_path,
                model,
                base_url,
            )
        except (
            OllamaUnavailableError,
            VectorIndexError,
            TimeoutError,
            ConnectionError,
            ValueError,
        ):
            provider = None

    text_by_id = {
        referral.derivacion_id: referral.text
        for referral in referrals
    }
    cases: list[dict[str, object]] = []

    def evaluate_case(index: ReferralVectorIndex | None = None) -> None:
        for referral_id, label in sorted(labels.items()):
            redacted = anonymize(text_by_id[referral_id])
            guide = evaluate_urgency(redacted)
            baseline = evaluate_fallback(redacted)
            baseline_urgency = baseline.urgency
            if baseline.requires_review and baseline_urgency != "Urgente":
                baseline_urgency = "Revisión humana"
            baseline_requires_review = baseline.requires_review

            if provider is not None and index is not None:
                knn_result = classify_neighbors(
                    index.search(
                        provider.embed_query(redacted),
                        exclude_referral_id=referral_id,
                    )
                )
                hybrid_proposal = select_specialty_proposal(
                    baseline,
                    knn_result,
                )
                component_specialty = knn_result.specialty
                component_urgency, guide_requires_review = (
                    combine_guide_and_semantic(guide, None)
                )
                component_specialty_requires_review = (
                    knn_result.requires_review
                )
                component_urgency_requires_review = (
                    guide.requires_review or guide_requires_review
                )
                component_requires_review = (
                    component_specialty_requires_review
                    or component_urgency_requires_review
                )
                component_specialty_review_reason = (
                    knn_result.review_reason
                )
                hybrid_specialty = hybrid_proposal.specialty
                hybrid_specialty_requires_review = (
                    hybrid_proposal.requires_review
                )
                hybrid_specialty_source = hybrid_proposal.source
                hybrid_urgency = component_urgency
                hybrid_urgency_requires_review = (
                    guide.requires_review or guide_requires_review
                )
                hybrid_requires_review = (
                    hybrid_specialty_requires_review
                    or hybrid_urgency_requires_review
                )
                if (
                    hybrid_requires_review
                    and hybrid_urgency not in {"Urgente", "Revisión humana"}
                ):
                    hybrid_urgency = "Revisión humana"
                if (
                    component_requires_review
                    and component_urgency not in {"Urgente", "Revisión humana"}
                ):
                    component_urgency = "Revisión humana"
            else:
                knn_result = None
                component_specialty = baseline.specialty
                component_urgency = baseline_urgency
                component_specialty_requires_review = (
                    baseline.specialty_requires_review
                )
                component_urgency_requires_review = (
                    baseline.urgency_requires_review
                )
                component_requires_review = baseline_requires_review
                component_specialty_review_reason = (
                    "fallback_ambiguous"
                    if baseline.specialty_requires_review
                    else None
                )
                hybrid_specialty = baseline.specialty
                hybrid_specialty_requires_review = (
                    baseline.specialty_requires_review
                )
                hybrid_specialty_source = "fallback"
                hybrid_urgency = baseline_urgency
                hybrid_urgency_requires_review = (
                    baseline.urgency_requires_review
                )
                hybrid_requires_review = baseline_requires_review

            if not component_urgency_requires_review:
                component_urgency_review_reason = None
            elif guide.urgency == "Urgente":
                component_urgency_review_reason = "urgent_rule"
            elif not guide.matched_rule_ids:
                component_urgency_review_reason = "no_matching_rule"
            else:
                component_urgency_review_reason = "conflicting_rules"

            component_wrong = (
                component_specialty != label.specialty
                or component_urgency != label.urgency
            )
            reason_parts = []
            if component_wrong:
                if component_specialty != label.specialty:
                    reason_parts.append(
                        (
                            knn_result.review_reason
                            if knn_result is not None
                            else None
                        )
                        or "specialty_vote_disagreement"
                    )
                if component_urgency != label.urgency:
                    reason_parts.append(
                        "urgency guide "
                        + (
                            ",".join(guide.matched_rule_ids)
                            or "no matching rule"
                        )
                    )
            cases.append(
                {
                    "referral_id": referral_id,
                    "expected_specialty": label.specialty,
                    "alarm_label": label.alarm,
                    "component_specialty": component_specialty,
                    "baseline_specialty": baseline.specialty,
                    "expected_urgency": label.urgency,
                    "component_urgency": component_urgency,
                    "baseline_urgency": baseline_urgency,
                    "component_requires_review": component_requires_review,
                    "component_specialty_requires_review": (
                        component_specialty_requires_review
                    ),
                    "component_urgency_requires_review": (
                        component_urgency_requires_review
                    ),
                    "component_other_requires_review": False,
                    "component_specialty_review_reason": (
                        component_specialty_review_reason
                    ),
                    "component_urgency_review_reason": (
                        component_urgency_review_reason
                    ),
                    "hybrid_specialty": hybrid_specialty,
                    "hybrid_urgency": hybrid_urgency,
                    "hybrid_requires_review": hybrid_requires_review,
                    "hybrid_specialty_requires_review": (
                        hybrid_specialty_requires_review
                    ),
                    "hybrid_urgency_requires_review": (
                        hybrid_urgency_requires_review
                    ),
                    "hybrid_specialty_source": hybrid_specialty_source,
                    "baseline_requires_review": baseline_requires_review,
                    "baseline_specialty_requires_review": (
                        baseline.specialty_requires_review
                    ),
                    "baseline_urgency_requires_review": (
                        baseline.urgency_requires_review
                    ),
                    "top_similarity": (
                        knn_result.top_similarity
                        if knn_result is not None
                        else None
                    ),
                    "neighbor_ids": (
                        list(knn_result.neighbor_ids)
                        if knn_result is not None
                        else []
                    ),
                    "specialty_votes": (
                        dict(knn_result.specialty_votes)
                        if knn_result is not None
                        else {}
                    ),
                    "guide_urgency": guide.urgency,
                    "urgency_rule_ids": list(guide.matched_rule_ids),
                    "negated_signals": list(guide.negated_signals),
                    "reason": "; ".join(reason_parts),
                }
            )

    if provider is not None:
        try:
            with ReferralVectorIndex(database_path) as index:
                evaluate_case(index)
        except (
            OllamaUnavailableError,
            VectorIndexError,
            TimeoutError,
            ConnectionError,
            ValueError,
        ):
            provider = None
            cases.clear()
            evaluate_case()
    else:
        evaluate_case()

    def confusion_matrix(
        actual_key: str,
        predicted_key: str,
        predicted_labels: tuple[str, ...],
    ) -> dict[str, dict[str, int]]:
        matrix = {
            label: {prediction: 0 for prediction in predicted_labels}
            for label in sorted({str(case[actual_key]) for case in cases})
        }
        for case in cases:
            actual = str(case[actual_key])
            predicted = str(case[predicted_key])
            matrix[actual][predicted] += 1
        return matrix

    def exact_accuracy(
        selected: list[dict[str, object]],
        actual_key: str,
        predicted_key: str,
    ) -> float | None:
        if not selected:
            return None
        return sum(
            case[actual_key] == case[predicted_key]
            for case in selected
        ) / len(selected)

    component_automatic = [
        case for case in cases
        if not case["component_requires_review"]
    ]
    baseline_automatic = [
        case for case in cases
        if not case["baseline_requires_review"]
    ]
    hybrid_automatic = [
        case for case in cases
        if not case["hybrid_requires_review"]
    ]
    component_urgent_as_regular = sum(
        case["expected_urgency"] == "Urgente"
        and case["component_urgency"] == "Regular"
        for case in cases
    )
    baseline_urgent_as_regular = sum(
        case["expected_urgency"] == "Urgente"
        and case["baseline_urgency"] == "Regular"
        for case in cases
    )
    hybrid_urgent_as_regular = sum(
        case["expected_urgency"] == "Urgente"
        and case["hybrid_urgency"] == "Regular"
        for case in cases
    )
    specialties = ALLOWED_SPECIALTIES
    urgencies = ("Urgente", "Preferente", "Regular", "Revisión humana")

    if audit_cases is not None:
        audit_cases.extend(cases)

    print(
        json.dumps(
            {
                "evaluated": len(labels),
                "component_mode": (
                    "hybrid_keyword_knn_leave_one_out"
                    if provider is not None
                    else "keyword_fallback"
                ),
                "component_specialty_accuracy": (
                    exact_accuracy(
                        cases,
                        "expected_specialty",
                        "component_specialty",
                    )
                ),
                "baseline_specialty_accuracy": (
                    exact_accuracy(
                        cases,
                        "expected_specialty",
                        "baseline_specialty",
                    )
                ),
                "component_urgency_accuracy": (
                    exact_accuracy(
                        cases,
                        "expected_urgency",
                        "component_urgency",
                    )
                ),
                "baseline_urgency_accuracy": (
                    exact_accuracy(
                        cases,
                        "expected_urgency",
                        "baseline_urgency",
                    )
                ),
                "hybrid_specialty_accuracy": exact_accuracy(
                    cases,
                    "expected_specialty",
                    "hybrid_specialty",
                ),
                "hybrid_urgency_accuracy": exact_accuracy(
                    cases,
                    "expected_urgency",
                    "hybrid_urgency",
                ),
                "component_urgent_as_regular": component_urgent_as_regular,
                "baseline_urgent_as_regular": baseline_urgent_as_regular,
                "hybrid_urgent_as_regular": hybrid_urgent_as_regular,
                "component_review_count": sum(
                    bool(case["component_requires_review"]) for case in cases
                ),
                "baseline_review_count": sum(
                    bool(case["baseline_requires_review"]) for case in cases
                ),
                "hybrid_review_count": sum(
                    bool(case["hybrid_requires_review"]) for case in cases
                ),
                "component_specialty_review_count": sum(
                    bool(case["component_specialty_requires_review"])
                    for case in cases
                ),
                "component_urgency_review_count": sum(
                    bool(case["component_urgency_requires_review"])
                    for case in cases
                ),
                "hybrid_specialty_review_count": sum(
                    bool(case["hybrid_specialty_requires_review"])
                    for case in cases
                ),
                "hybrid_urgency_review_count": sum(
                    bool(case["hybrid_urgency_requires_review"])
                    for case in cases
                ),
                "baseline_specialty_review_count": sum(
                    bool(case["baseline_specialty_requires_review"])
                    for case in cases
                ),
                "baseline_urgency_review_count": sum(
                    bool(case["baseline_urgency_requires_review"])
                    for case in cases
                ),
                "component_automatic_count": len(component_automatic),
                "component_coverage": (
                    len(component_automatic) / len(cases) if cases else 0.0
                ),
                "component_specialty_accuracy_when_automatic": exact_accuracy(
                    component_automatic,
                    "expected_specialty",
                    "component_specialty",
                ),
                "component_urgency_accuracy_when_automatic": exact_accuracy(
                    component_automatic,
                    "expected_urgency",
                    "component_urgency",
                ),
                "baseline_automatic_count": len(baseline_automatic),
                "baseline_coverage": (
                    len(baseline_automatic) / len(cases) if cases else 0.0
                ),
                "hybrid_automatic_count": len(hybrid_automatic),
                "hybrid_coverage": (
                    len(hybrid_automatic) / len(cases) if cases else 0.0
                ),
                "hybrid_specialty_accuracy_when_automatic": exact_accuracy(
                    hybrid_automatic,
                    "expected_specialty",
                    "hybrid_specialty",
                ),
                "hybrid_urgency_accuracy_when_automatic": exact_accuracy(
                    hybrid_automatic,
                    "expected_urgency",
                    "hybrid_urgency",
                ),
                "baseline_specialty_accuracy_when_automatic": exact_accuracy(
                    baseline_automatic,
                    "expected_specialty",
                    "baseline_specialty",
                ),
                "baseline_urgency_accuracy_when_automatic": exact_accuracy(
                    baseline_automatic,
                    "expected_urgency",
                    "baseline_urgency",
                ),
                "component_confusion": {
                    "specialty": confusion_matrix(
                        "expected_specialty",
                        "component_specialty",
                        specialties,
                    ),
                    "urgency": confusion_matrix(
                        "expected_urgency",
                        "component_urgency",
                        urgencies,
                    ),
                },
                "baseline_confusion": {
                    "specialty": confusion_matrix(
                        "expected_specialty",
                        "baseline_specialty",
                        specialties,
                    ),
                    "urgency": confusion_matrix(
                        "expected_urgency",
                        "baseline_urgency",
                        urgencies,
                    ),
                },
                "hybrid_confusion": {
                    "specialty": confusion_matrix(
                        "expected_specialty",
                        "hybrid_specialty",
                        specialties,
                    ),
                    "urgency": confusion_matrix(
                        "expected_urgency",
                        "hybrid_urgency",
                        urgencies,
                    ),
                },
                "errors": sorted(
                    [
                        case
                        for case in cases
                        if (
                            case["component_specialty"]
                            != case["expected_specialty"]
                            or case["component_urgency"]
                            != case["expected_urgency"]
                        )
                    ],
                    key=lambda error: (
                        error["component_specialty"]
                        == error["expected_specialty"],
                        error["component_urgency"]
                        == error["expected_urgency"],
                        error["referral_id"],
                    ),
                )[:3],
                "hybrid_errors": sorted(
                    [
                        case
                        for case in cases
                        if (
                            case["hybrid_specialty"]
                            != case["expected_specialty"]
                            or case["hybrid_urgency"]
                            != case["expected_urgency"]
                        )
                    ],
                    key=lambda error: (
                        error["hybrid_specialty"]
                        == error["expected_specialty"],
                        error["hybrid_urgency"]
                        == error["expected_urgency"],
                        error["referral_id"],
                    ),
                )[:3],
            },
            ensure_ascii=False,
            indent=4
        )
    )
    return 1 if (
        component_urgent_as_regular
        or baseline_urgent_as_regular
        or hybrid_urgent_as_regular
    ) else 0


def build_parser() -> argparse.ArgumentParser:
    """Build the terminal command parser."""
    parser = argparse.ArgumentParser(
        prog="derivaciones",
        description="Manage fictitious medical-referral proposals.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize the labeled vector index.")
    subparsers.add_parser("batch", help="Write batch CSV outputs for all referrals.")
    subparsers.add_parser("evaluate", help="Evaluate the 40 labeled referrals.")

    query = subparsers.add_parser("query", help="Classify one referral.")
    query.add_argument("--text", help="Referral text; omit to read stdin.")
    query.add_argument("--id", default="DER-QUERY")

    for subparser in (subparsers.choices["init"], subparsers.choices["batch"],
                      subparsers.choices["evaluate"], subparsers.choices["query"]):
        subparser.add_argument(
            "--referrals",
            type=Path,
            default=DEFAULT_REFERRALS,
        )
        subparser.add_argument(
            "--labels",
            type=Path,
            default=DEFAULT_LABELS,
        )
        subparser.add_argument(
            "--database",
            type=Path,
            default=DEFAULT_DATABASE,
        )
        subparser.add_argument(
            "--model",
            default="embeddinggemma-2:latest",
        )
        subparser.add_argument(
            "--base-url",
            default="http://localhost:11434",
        )

    subparsers.choices["batch"].add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the terminal application."""
    args = build_parser().parse_args(argv)
    if args.command == "init":
        try:
            initialize_index(
                args.referrals,
                args.labels,
                args.database,
                args.model,
                args.base_url,
            )
            return 0
        except OllamaUnavailableError as exc:
            print(str(exc))
            return 1
    if args.command == "batch":
        return run_batch(
            args.referrals,
            args.labels,
            args.database,
            args.output,
            args.model,
            args.base_url,
        )
    if args.command == "evaluate":
        return run_evaluation(
            args.referrals,
            args.labels,
            args.database,
            args.model,
            args.base_url,
        )
    if args.command == "query":
        text = args.text
        if text is None:
            text = input("Derivación: ").strip()
        if not text:
            print("Refusal: empty referral.")
            return 2
        return run_query(
            text,
            args.id,
            args.referrals,
            args.labels,
            args.database,
            args.model,
            args.base_url,
        )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())