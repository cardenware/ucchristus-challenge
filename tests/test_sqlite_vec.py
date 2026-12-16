from contextlib import closing
import sqlite3
import tempfile
from pathlib import Path
import unittest

from src.infrastructure.sqlite_vec import ReferralVectorIndex


class TestDiagnosticsMigration(unittest.TestCase):
    def test_existing_diagnostics_table_gains_review_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "derivaciones.sqlite"
            with closing(sqlite3.connect(database)) as connection:
                connection.execute(
                    """
                    CREATE TABLE diagnostics (
                        referral_id TEXT PRIMARY KEY,
                        fallback INTEGER NOT NULL,
                        requires_review INTEGER NOT NULL DEFAULT 0,
                        review_reason TEXT
                    )
                    """
                )
                connection.commit()

            with ReferralVectorIndex(database) as index:
                columns = {
                    row[1]
                    for row in index.connection.execute(
                        "PRAGMA table_info(diagnostics)"
                    ).fetchall()
                }

        self.assertIn("specialty_requires_review", columns)
        self.assertIn("urgency_requires_review", columns)
        self.assertIn("other_requires_review", columns)
        self.assertIn("specialty_source", columns)


if __name__ == "__main__":
    unittest.main()
