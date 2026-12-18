"""Centralized project paths and file-system operations."""

from collections.abc import Iterable
import csv
import hashlib
from pathlib import Path

from src.config.settings import REVIEW_OUTPUT_NAME


def ensure_directory(directory: str | Path) -> Path:
    """Create a directory if needed and return its Path."""
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_parent(path: str | Path) -> Path:
    """Ensure the parent directory of a path exists."""
    return ensure_directory(Path(path).parent)


def open_csv(path: str | Path, mode: str):
    """Open a CSV file using UTF-8 and CSV newline handling."""
    return Path(path).open(mode, encoding="utf-8", newline="")


def read_bytes(path: str | Path) -> bytes:
    """Read bytes from a file."""
    return Path(path).read_bytes()


def remove_file(path: str | Path) -> None:
    """Remove a file if it exists."""
    Path(path).unlink(missing_ok=True)


def review_output_path(primary_output: str | Path) -> Path:
    """Place the review CSV beside a configured primary output."""
    return Path(primary_output).with_name(REVIEW_OUTPUT_NAME)


def source_hash(
    referral_path: str | Path,
    label_path: str | Path,
    redaction_config: str,
    urgency_rule_version: str,
) -> str:
    """Hash source files and the configuration identity used for indexing."""
    digest = hashlib.sha256()
    digest.update(read_bytes(referral_path))
    digest.update(read_bytes(label_path))
    digest.update(
        f"{redaction_config}|{urgency_rule_version}".encode("utf-8")
    )
    return digest.hexdigest()


def write_csv_atomic(
    path: str | Path,
    fieldnames: Iterable[str],
    rows: Iterable[dict[str, object]],
) -> None:
    """Validate and atomically replace a CSV file."""
    output_path = Path(path)
    ensure_parent(output_path)
    temporary_path = output_path.with_name(f"{output_path.name}.tmp")
    try:
        with open_csv(temporary_path, "w") as handle:
            writer = csv.DictWriter(handle, fieldnames=tuple(fieldnames))
            writer.writeheader()
            writer.writerows(rows)
        temporary_path.replace(output_path)
    finally:
        remove_file(temporary_path)
