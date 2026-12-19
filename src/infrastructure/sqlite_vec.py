"""Versioned SQLite/sqlite-vec storage for labeled referral embeddings."""

import sqlite3
from collections.abc import Mapping
from pathlib import Path

import sqlite_vec

from src.application.ports import ReferralIndex
from src.core.entities import LabeledReferral, Neighbor
from src.utils.folders import ensure_parent


SCHEMA_VERSION = "4"


class VectorIndexError(RuntimeError):
    """Raised when the SQLite vector index cannot be used safely."""


class ReferralVectorIndex(ReferralIndex):
    """One versioned SQLite store for vectors and privacy-safe diagnostics."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        ensure_parent(self.database_path)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.enable_load_extension(True)
        try:
            sqlite_vec.load(self.connection)
        except sqlite3.OperationalError as exc:
            self.connection.close()
            raise VectorIndexError(
                "sqlite-vec could not be loaded."
            ) from exc
        self.connection.enable_load_extension(False)
        self._initialize_schema()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "ReferralVectorIndex":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _initialize_schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS index_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS labeled_referrals (
                rowid INTEGER PRIMARY KEY,
                derivacion_id TEXT NOT NULL UNIQUE,
                specialty TEXT NOT NULL,
                urgency TEXT NOT NULL,
                alarm_status INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS diagnostics (
                referral_id TEXT PRIMARY KEY,
                knn_specialty TEXT,
                top_similarity REAL,
                neighbor_ids TEXT,
                specialty_votes TEXT,
                urgency_rule_ids TEXT,
                negated_signals TEXT,
                fallback INTEGER NOT NULL,
                requires_review INTEGER NOT NULL DEFAULT 0,
                specialty_requires_review INTEGER NOT NULL DEFAULT 0,
                urgency_requires_review INTEGER NOT NULL DEFAULT 0,
                other_requires_review INTEGER NOT NULL DEFAULT 0,
                specialty_source TEXT NOT NULL DEFAULT 'fallback',
                review_reason TEXT,
                final_specialty TEXT,
                final_urgency TEXT
            );
            """
        )
        columns = {
            row[1]
            for row in self.connection.execute(
                "PRAGMA table_info(diagnostics)"
            ).fetchall()
        }
        migrations = {
            "requires_review": (
                "ALTER TABLE diagnostics ADD COLUMN "
                "requires_review INTEGER NOT NULL DEFAULT 0"
            ),
            "specialty_requires_review": (
                "ALTER TABLE diagnostics ADD COLUMN "
                "specialty_requires_review INTEGER NOT NULL DEFAULT 0"
            ),
            "urgency_requires_review": (
                "ALTER TABLE diagnostics ADD COLUMN "
                "urgency_requires_review INTEGER NOT NULL DEFAULT 0"
            ),
            "other_requires_review": (
                "ALTER TABLE diagnostics ADD COLUMN "
                "other_requires_review INTEGER NOT NULL DEFAULT 0"
            ),
            "specialty_source": (
                "ALTER TABLE diagnostics ADD COLUMN "
                "specialty_source TEXT NOT NULL DEFAULT 'fallback'"
            ),
        }
        for column, statement in migrations.items():
            if column not in columns:
                self.connection.execute(statement)

    def initialize_vectors(
        self,
        labels: dict[str, LabeledReferral],
        vectors: dict[str, list[float]],
        model_name: str,
        source_hash: str,
        redaction_config: str,
        urgency_rule_version: str,
    ) -> None:
        """Replace the active index only after dimensions and labels validate."""
        if set(labels) != set(vectors):
            raise VectorIndexError(
                "Every labeled referral must have exactly one embedding."
            )
        if not vectors:
            raise VectorIndexError("Cannot initialize an empty vector index.")

        dimensions = {len(vector) for vector in vectors.values()}
        if len(dimensions) != 1:
            raise VectorIndexError("Embeddings have inconsistent dimensions.")
        dimension = dimensions.pop()

        try:
            self.connection.execute(
                "BEGIN"
            )
            self.connection.execute(
                "DROP TABLE IF EXISTS referral_vectors"
            )
            self.connection.execute(
                f"CREATE VIRTUAL TABLE referral_vectors "
                f"USING vec0(embedding float[{dimension}])"
            )
            self.connection.execute(
                "DELETE FROM labeled_referrals"
            )

            for row_number, referral_id in enumerate(sorted(labels), start=1):
                label = labels[referral_id]
                vector = vectors[referral_id]
                self.connection.execute(
                    """
                    INSERT INTO labeled_referrals (
                        rowid, derivacion_id, specialty, urgency, alarm_status
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        row_number,
                        referral_id,
                        label.specialty,
                        label.urgency,
                        1 if label.alarm else 0,
                    ),
                )
                self.connection.execute(
                    """
                    INSERT INTO referral_vectors(rowid, embedding)
                    VALUES (?, ?)
                    """,
                    (
                        row_number,
                        sqlite_vec.serialize_float32(vector),
                    ),
                )

            metadata = {
                "schema_version": SCHEMA_VERSION,
                "model_name": model_name,
                "dimension": str(dimension),
                "source_hash": source_hash,
                "redaction_config": redaction_config,
                "urgency_rule_version": urgency_rule_version,
            }
            self.connection.execute("DELETE FROM index_metadata")
            self.connection.executemany(
                "INSERT INTO index_metadata(key, value) VALUES (?, ?)",
                metadata.items(),
            )
            self.connection.commit()
        except Exception as exc:
            self.connection.rollback()
            raise VectorIndexError(
                "The staged vector index could not be activated."
            ) from exc

    def metadata_matches(
        self,
        model_name: str,
        source_hash: str,
        redaction_config: str,
        urgency_rule_version: str,
        expected_rows: int,
    ) -> bool:
        """Check whether the active index matches current source/configuration."""
        metadata = dict(
            self.connection.execute(
                "SELECT key, value FROM index_metadata"
            ).fetchall()
        )
        if not self.has_active_index():
            return False
        try:
            label_count = self.connection.execute(
                "SELECT COUNT(*) FROM labeled_referrals"
            ).fetchone()[0]
            vector_count = self.connection.execute(
                "SELECT COUNT(*) FROM referral_vectors"
            ).fetchone()[0]
        except sqlite3.OperationalError:
            return False

        return (
            label_count == expected_rows
            and vector_count == expected_rows
            and metadata.get("schema_version") == SCHEMA_VERSION
            and metadata.get("model_name") == model_name
            and metadata.get("source_hash") == source_hash
            and metadata.get("redaction_config") == redaction_config
            and metadata.get("urgency_rule_version") == urgency_rule_version
        )

    def search(
        self,
        query_vector: list[float],
        limit: int = 5,
        exclude_referral_id: str | None = None,
    ) -> list[Neighbor]:
        """Return the nearest labeled referrals by cosine similarity."""
        dimension_row = self.connection.execute(
            "SELECT value FROM index_metadata WHERE key = 'dimension'"
        ).fetchone()
        if dimension_row is None:
            return []
        dimension = int(dimension_row[0])
        if len(query_vector) != dimension:
            raise VectorIndexError(
                "Query embedding dimension differs from the active index."
            )

        query_blob = sqlite_vec.serialize_float32(query_vector)
        self.connection.enable_load_extension(True)
        sqlite_vec.load(self.connection)
        self.connection.enable_load_extension(False)
        if exclude_referral_id is None:
            rows = self.connection.execute(
                """
                SELECT lr.derivacion_id, lr.specialty, lr.urgency,
                       1.0 - vec_distance_cosine(v.embedding, ?) AS similarity
                FROM referral_vectors AS v
                JOIN labeled_referrals AS lr ON lr.rowid = v.rowid
                ORDER BY vec_distance_cosine(v.embedding, ?)
                LIMIT ?
                """,
                (query_blob, query_blob, limit),
            ).fetchall()
        else:
            rows = self.connection.execute(
                """
                SELECT lr.derivacion_id, lr.specialty, lr.urgency,
                       1.0 - vec_distance_cosine(v.embedding, ?) AS similarity
                FROM referral_vectors AS v
                JOIN labeled_referrals AS lr ON lr.rowid = v.rowid
                WHERE lr.derivacion_id != ?
                ORDER BY vec_distance_cosine(v.embedding, ?)
                LIMIT ?
                """,
                (query_blob, exclude_referral_id, query_blob, limit),
            ).fetchall()

        return [
            Neighbor(
                referral_id=row[0],
                specialty=row[1],
                urgency=row[2],
                similarity=float(row[3]),
            )
            for row in rows
        ]

    def has_active_index(self) -> bool:
        """Report whether the store contains labeled vectors."""
        return (
            self.connection.execute(
                "SELECT COUNT(*) FROM labeled_referrals"
            ).fetchone()[0]
            > 0
        )

    def write_diagnostic(
        self,
        values: Mapping[str, object],
    ) -> None:
        """Write one privacy-safe result diagnostic."""
        self.connection.execute(
            """
            INSERT OR REPLACE INTO diagnostics (
                referral_id, knn_specialty, top_similarity, neighbor_ids,
                specialty_votes, urgency_rule_ids, negated_signals,
                fallback, requires_review, specialty_requires_review,
                urgency_requires_review, other_requires_review,
                specialty_source, review_reason, final_specialty,
                final_urgency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                values["referral_id"],
                values.get("knn_specialty"),
                values.get("top_similarity"),
                values.get("neighbor_ids"),
                values.get("specialty_votes"),
                values.get("urgency_rule_ids"),
                values.get("negated_signals"),
                int(bool(values.get("fallback"))),
                int(bool(values.get("requires_review"))),
                int(bool(values.get("specialty_requires_review"))),
                int(bool(values.get("urgency_requires_review"))),
                int(bool(values.get("other_requires_review"))),
                values.get("specialty_source", "fallback"),
                values.get("review_reason"),
                values.get("final_specialty"),
                values.get("final_urgency"),
            ),
        )
        self.connection.commit()
