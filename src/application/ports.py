"""Ports consumed by the referral application."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from src.core.entities import LabeledReferral, Neighbor


class EmbeddingProvider(Protocol):
    """Port for generating vectors from anonymized text."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed one or more texts."""

    def embed_query(self, text: str) -> list[float]:
        """Embed one text query."""


class ReferralIndex(Protocol):
    """Port for the labeled semantic index and diagnostics sink."""

    def __enter__(self) -> "ReferralIndex":
        """Open the adapter resource."""

    def __exit__(self, *_: object) -> None:
        """Close the adapter resource."""

    def close(self) -> None:
        """Close the adapter resource."""

    def has_active_index(self) -> bool:
        """Report whether labeled vectors are available."""

    def metadata_matches(
        self,
        model_name: str,
        source_hash: str,
        redaction_config: str,
        urgency_rule_version: str,
        expected_rows: int,
    ) -> bool:
        """Check whether the current index can be reused."""

    def initialize_vectors(
        self,
        labels: dict[str, LabeledReferral],
        vectors: dict[str, list[float]],
        model_name: str,
        source_hash: str,
        redaction_config: str,
        urgency_rule_version: str,
    ) -> None:
        """Activate a validated vector index."""

    def search(
        self,
        query_vector: list[float],
        limit: int = 5,
        exclude_referral_id: str | None = None,
    ) -> list[Neighbor]:
        """Search the labeled vector index."""

    def write_diagnostic(self, values: Mapping[str, object]) -> None:
        """Persist privacy-safe diagnostic values."""
