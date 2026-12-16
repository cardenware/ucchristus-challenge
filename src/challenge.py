"""Terminal application for the fictitious medical-referral prototype."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.anonymizer import AnonymizationError, anonymize
from src.core.classifier import classify_neighbors
from src.core.urgency import combine_guide_and_semantic, evaluate_fallback, evaluate_urgency
from src.infrastructure.loaders import load_labels, load_referrals
from src.infrastructure.ollama import (
    OllamaUnavailableError,
    create_embeddings,
    ollama_fallback,
)
from src.infrastructure.sqlite_vec import ReferralVectorIndex


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REFERRALS = ROOT / "06_derivaciones" / "derivaciones.csv"
DEFAULT_LABELS = ROOT / "06_derivaciones" / "etiquetas.csv"
DEFAULT_OUTPUT = ROOT / "06_derivaciones" / "salida.csv"
DEFAULT_DATABASE = ROOT / "derivaciones.sqlite"


def _source_hash(referral_path: Path, label_path: Path) -> str:
    """Hash the challenge source files and redaction/config identity."""
    digest = hashlib.sha256()
    for path in (referral_path, label_path):
        digest.update(path.read_bytes())
    digest.update(b"es_core_news_lg|regex-v1|urgency-v1")
    return digest.hexdigest()


def _embedding_provider(model: str, base_url: str):
    try:
        return create_embeddings(model=model, base_url=base_url)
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
    label_text = _build_redacted_label_text(referral_path, labels)
    provider = _embedding_provider(model, base_url)
    if provider is None:
        raise OllamaUnavailableError(
            "Ollama is unavailable; the fallback does not require an index."
        )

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
            source_hash=_source_hash(referral_path, label_path),
            redaction_config="es_core_news_lg|regex-v1",
            urgency_rule_version="urgency-v1",
        )
    return True


def _explanation(redacted_text: str, specialty: str, urgency: str) -> str:
    """Create a short explanation with redacted source text."""
    words = redacted_text.split()
    cited = " ".join(words[:8]).strip(" ,.;:")
    if not cited:
        cited = "texto sin datos relevantes"
    return (
        f"Texto: {cited}. Propuesta {specialty}, prioridad {urgency}."
    )[:300]


def process_referral(
    referral_id: str,
    text: str,
    labels: dict[str, object],
    index: ReferralVectorIndex | None,
    provider,
) -> dict[str, object]:
    """Process one referral through redaction, KNN, guide, and fallback."""
    try:
        redacted = anonymize(text)
    except AnonymizationError:
        return {
            "derivacion_id": referral_id,
            "especialidad": "Revisión humana",
            "urgencia": "Revisión humana",
            "explicacion": "Texto no pudo ser anonimizado con seguridad.",
            "confianza": 0.0,
            "_knn_specialty": "Revisión humana",
            "_fallback": False,
            "_review_reason": "redaction_failure",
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
            knn_specialty = knn_result.specialty
            top_similarity = knn_result.top_similarity
            neighbor_ids = knn_result.neighbor_ids
            specialty_votes = knn_result.specialty_votes
            review_reason = knn_result.review_reason
        else:
            fallback = ollama_fallback(redacted)
            knn_specialty = "Revisión humana"
            final_specialty = (
                fallback.specialty
                if fallback.specialty in {"Cardiología", "Traumatología",
                                          "Dermatología", "Gastroenterología",
                                          "Salud mental", "Otra"}
                else "Revisión humana"
            )
            final_urgency = fallback.urgency
            review_reason = "ollama_fallback" if fallback.requires_review else None
            return {
                "derivacion_id": referral_id,
                "especialidad": final_specialty,
                "urgencia": final_urgency,
                "explicacion": _explanation(
                    redacted,
                    final_specialty,
                    final_urgency,
                ),
                "confianza": 0.0,
                "_knn_specialty": "Revisión humana",
                "_fallback": True,
                "_review_reason": review_reason,
                "_guide_rule_ids": guide.matched_rule_ids,
                "_neighbor_ids": (),
            }
    except Exception:
        fallback = ollama_fallback(redacted)
        return {
            "derivacion_id": referral_id,
            "especialidad": (
                fallback.specialty
                if fallback.specialty in {
                    "Cardiología",
                    "Traumatología",
                    "Dermatología",
                    "Gastroenterología",
                    "Salud mental",
                    "Otra",
                }
                else "Revisión humana"
            ),
            "urgencia": fallback.urgency,
            "explicacion": _explanation(
                redacted,
                fallback.specialty,
                fallback.urgency,
            ),
            "confianza": 0.0,
            "_knn_specialty": "Revisión humana",
            "_fallback": True,
            "_review_reason": "ollama_fallback",
            "_guide_rule_ids": guide.matched_rule_ids,
            "_neighbor_ids": (),
        }

    semantic_priority = None
    if neighbors:
        priority_votes: dict[str, int] = {}
        for neighbor in neighbors:
            priority_votes[neighbor.urgency] = priority_votes.get(neighbor.urgency, 0) + 1
        semantic_priority = max(priority_votes, key=priority_votes.get)

    final_urgency, urgency_review = combine_guide_and_semantic(
        guide,
        semantic_priority,
    )

    final_specialty = knn_specialty
    review_reason = review_reason or (
        "urgent_or_guide_review" if urgency_review else None
    )
    if urgency_review:
        final_specialty = final_specialty
        final_urgency = (
            "Urgente"
            if final_urgency == "Urgente"
            else "Revisión humana"
            if guide.urgency != "Preferente"
            else "Preferente"
        )

    return {
        "derivacion_id": referral_id,
        "especialidad": final_specialty,
        "urgencia": final_urgency,
        "explicacion": _explanation(redacted, final_specialty, final_urgency),
        "confianza": top_similarity,
        "_knn_specialty": knn_specialty,
        "_fallback": False,
        "_review_reason": review_reason,
        "_guide_rule_ids": guide.matched_rule_ids,
        "_neighbor_ids": neighbor_ids,
        "_specialty_votes": specialty_votes,
    }


def write_output(results: Iterable[dict[str, object]], output_path: Path) -> None:
    """Write a validated batch CSV atomically."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(".csv.tmp")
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


def run_batch(
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    output_path: Path,
    model: str,
    base_url: str,
) -> int:
    """Process all referrals and write salida.csv."""
    referrals = load_referrals(referral_path)
    labels = load_labels(label_path)
    provider = _embedding_provider(model, base_url)
    index = ReferralVectorIndex(database_path) if provider is not None else None

    if index is not None:
        try:
            if not index.has_active_index():
                initialize_index(
                    referral_path,
                    label_path,
                    database_path,
                    model,
                    base_url,
                )
        except Exception:
            index.close()
            index = None

    results = []
    active_index = index
    for referral in referrals:
        result = process_referral(
            referral.derivacion_id,
            referral.text,
            labels,
            active_index,
            provider,
        )
        results.append(result)
        if active_index is not None:
            active_index.write_diagnostic(
                {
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
                    "negated_signals": json.dumps([]),
                    "fallback": result["_fallback"],
                    "review_reason": result["_review_reason"],
                    "final_specialty": result["especialidad"],
                    "final_urgency": result["urgencia"],
                }
            )
    if active_index is not None:
        active_index.close()
    write_output(results, output_path)
    return 0


class _NullContext:
    """Minimal context manager for fallback-only batches."""

    def __enter__(self):
        return None

    def __exit__(self, *_: object) -> None:
        return None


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
    index = ReferralVectorIndex(database_path) if provider is not None else None
    if index is not None and not index.has_active_index():
        try:
            initialize_index(
                referral_path,
                label_path,
                database_path,
                model,
                base_url,
            )
        except Exception:
            index.close()
            index = None
    result = process_referral(
        referral_id,
        text,
        labels,
        index,
        provider,
    )
    print(
        json.dumps(
            {
                "derivacion_id": result["derivacion_id"],
                "especialidad": result["especialidad"],
                "urgencia": result["urgencia"],
                "explicacion": result["explicacion"],
                "confianza": result["confianza"],
            },
            ensure_ascii=False,
        )
    )
    if index is not None:
        index.close()
    return 0


def run_evaluation(
    referral_path: Path,
    label_path: Path,
    database_path: Path,
    model: str,
    base_url: str,
) -> int:
    """Run leave-one-out evaluation on the 40 labeled referrals."""
    referrals = load_referrals(referral_path)
    labels = load_labels(label_path)
    provider = _embedding_provider(model, base_url)
    if provider is None:
        print(
            json.dumps(
                {
                    "fallback_only": True,
                    "evaluated": len(labels),
                },
                ensure_ascii=False,
            )
        )
        return 0

    try:
        initialize_index(
            referral_path,
            label_path,
            database_path,
            model,
            base_url,
        )
    except Exception as exc:
        print(
            json.dumps(
                {"error": str(exc)},
                ensure_ascii=False,
            )
        )
        return 1

    text_by_id = {
        referral.derivacion_id: referral.text
        for referral in referrals
    }
    correct_specialties = 0
    urgent_as_regular = 0
    review_count = 0
    errors: list[dict[str, object]] = []

    with ReferralVectorIndex(database_path) as index:
        for referral_id, label in sorted(labels.items()):
            redacted = anonymize(text_by_id[referral_id])
            query_vector = provider.embed_query(redacted)
            neighbors = index.search(
                query_vector,
                exclude_referral_id=referral_id,
            )
            knn_result = classify_neighbors(neighbors)
            guide = evaluate_urgency(redacted)
            semantic_priority = None
            if neighbors:
                priority_votes: dict[str, int] = {}
                for neighbor in neighbors:
                    priority_votes[neighbor.urgency] = (
                        priority_votes.get(neighbor.urgency, 0) + 1
                    )
                semantic_priority = max(priority_votes, key=priority_votes.get)
            final_urgency, requires_review = combine_guide_and_semantic(
                guide,
                semantic_priority,
            )

            if knn_result.requires_review:
                review_count += 1
            if requires_review:
                review_count += 1
            if knn_result.specialty == label.specialty:
                correct_specialties += 1
            if label.urgency == "Urgente" and final_urgency == "Regular":
                urgent_as_regular += 1
            if (
                knn_result.specialty != label.specialty
                or final_urgency != label.urgency
                or urgent_as_regular
            ) and len(errors) < 3:
                errors.append(
                    {
                        "derivacion_id": referral_id,
                        "expected_specialty": label.specialty,
                        "suggested_specialty": knn_result.specialty,
                        "expected_urgency": label.urgency,
                        "suggested_urgency": final_urgency,
                        "top_similarity": knn_result.top_similarity,
                        "reason": knn_result.review_reason or "guide_or_neighbor",
                    }
                )

    print(
        json.dumps(
            {
                "evaluated": len(labels),
                "specialty_accuracy": (
                    correct_specialties / len(labels)
                    if labels
                    else 0.0
                ),
                "urgent_as_regular": urgent_as_regular,
                "review_count": review_count,
                "reviewed": review_count,
                "errors": errors,
            },
            ensure_ascii=False,
        )
    )
    return 1 if urgent_as_regular else 0


def build_parser() -> argparse.ArgumentParser:
    """Build the terminal command parser."""
    parser = argparse.ArgumentParser(
        prog="derivaciones",
        description="Manage fictitious medical-referral proposals.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize the labeled vector index.")
    subparsers.add_parser("batch", help="Write salida.csv for all referrals.")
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