"""Five-neighbor cosine specialty classifier."""

from dataclasses import dataclass
from math import sqrt

from src.config.settings import SPECIALTY_KNN_THRESHOLD
from src.core.urgency import ALLOWED_SPECIALTIES, FallbackDecision, fallback_specialty

ADDITIONAL_SPECIALTY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Dermatología": ("acné", "acne"),
    "Gastroenterología": ("deposiciones negras", "melena", "reflujo", "colonoscop"),
    "Salud mental": ("crisis de angustia", "ánimo bajo", "animo bajo"),
    "Otra": ("oftalmolog", "miopía", "miopia"),
}


@dataclass(frozen=True, slots=True)
class Neighbor:
    """One labeled vector and its cosine similarity."""

    referral_id: str
    specialty: str
    urgency: str
    similarity: float


@dataclass(frozen=True, slots=True)
class KNNResult:
    """Specialty-only KNN result."""

    specialty: str
    top_similarity: float
    neighbor_ids: tuple[str, ...]
    specialty_votes: dict[str, int]
    requires_review: bool
    review_reason: str | None


@dataclass(frozen=True, slots=True)
class SpecialtyProposal:
    """Selected specialty source and its review status."""

    specialty: str
    source: str
    requires_review: bool
    review_reason: str | None


def select_specialty_proposal(
    keyword_decision: FallbackDecision,
    knn_result: KNNResult,
    text: str | None = None,
) -> SpecialtyProposal:
    """Prefer a resolved keyword result; use KNN when keywords are uncertain."""
    if text is not None and (
        keyword_decision.specialty_requires_review
        or keyword_decision.specialty == "Otra"
    ):
        expanded_specialty = fallback_specialty(
            text,
            additional_keywords=ADDITIONAL_SPECIALTY_KEYWORDS,
        )
        if expanded_specialty in ALLOWED_SPECIALTIES and (
            keyword_decision.specialty_requires_review
            or expanded_specialty != keyword_decision.specialty
        ):
            return SpecialtyProposal(
                specialty=expanded_specialty,
                source="keyword",
                requires_review=True,
                review_reason="additional_keyword",
            )
    if (
        not keyword_decision.specialty_requires_review
        and keyword_decision.specialty in ALLOWED_SPECIALTIES
    ):
        return SpecialtyProposal(
            specialty=keyword_decision.specialty,
            source="keyword",
            requires_review=False,
            review_reason=None,
        )
    return SpecialtyProposal(
        specialty=knn_result.specialty,
        source="knn",
        requires_review=knn_result.requires_review,
        review_reason=knn_result.review_reason,
    )


def normalize(vector: list[float]) -> list[float]:
    """Normalize a vector for cosine scoring."""
    magnitude = sqrt(sum(value * value for value in vector))
    if magnitude == 0:
        return [0.0] * len(vector)
    return [value / magnitude for value in vector]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    """Calculate cosine similarity between normalized vectors."""
    if len(left) != len(right):
        raise ValueError("Vector dimensions differ.")
    left_normalized = normalize(left)
    right_normalized = normalize(right)
    return max(
        -1.0,
        min(1.0, sum(a * b for a, b in zip(left_normalized, right_normalized))),
    )


def classify_neighbors(
    neighbors: list[Neighbor],
    threshold: float = SPECIALTY_KNN_THRESHOLD,
) -> KNNResult:
    """Rank five neighbors and require a 3-of-5 specialty majority."""
    ranked = sorted(neighbors, key=lambda neighbor: neighbor.similarity, reverse=True)[:5]
    top_similarity = ranked[0].similarity if ranked else 0.0
    neighbor_ids = tuple(neighbor.referral_id for neighbor in ranked)
    votes: dict[str, int] = {}
    for neighbor in ranked:
        votes[neighbor.specialty] = votes.get(neighbor.specialty, 0) + 1
    plurality = max(
        votes,
        key=lambda specialty: (votes[specialty], specialty in ALLOWED_SPECIALTIES),
        default="Otra",
    )
    if plurality not in ALLOWED_SPECIALTIES:
        plurality = "Otra"

    if top_similarity < threshold:
        return KNNResult(
            plurality,
            top_similarity,
            neighbor_ids,
            votes,
            True,
            "low_similarity",
        )

    majority_count = max(votes.values(), default=0)
    if majority_count < 3:
        return KNNResult(
            plurality,
            top_similarity,
            neighbor_ids,
            votes,
            True,
            "no_clear_specialty_majority",
        )

    winners = [specialty for specialty, count in votes.items() if count == majority_count]
    if len(winners) != 1:
        return KNNResult(
            plurality,
            top_similarity,
            neighbor_ids,
            votes,
            True,
            "tie",
        )

    return KNNResult(
        winners[0],
        top_similarity,
        neighbor_ids,
        votes,
        False,
        None,
    )
