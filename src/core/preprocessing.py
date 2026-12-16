"""Text preprocessing and personal-data redaction."""

from collections.abc import Callable
import re


PATTERNS: dict[str, str] = {
    "RUT": r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b",
    "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "PHONE": r"(?<!\w)(?:\+?56\s?)?9\s?\d{4}\s?\d{4}(?!\w)",
    "PERSONA": (
        r"(?<=Paciente\s)"
        r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+"
        r"(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,2}"
    ),
}

ENTITY_LABELS: dict[str, str] = {
    "PER": "PERSONA",
    "ORG": "ORGANIZACION",
    "LOC": "UBICACION",
}

LABEL_PRIORITY: dict[str, int] = {
    "RUT": 5,
    "EMAIL": 5,
    "PHONE": 5,
    "PERSONA": 4,
    "ORGANIZACION": 3,
    "UBICACION": 3,
}


class AnonymizationError(RuntimeError):
    """Raised when text cannot be anonymized safely."""


def _merge_replacements(
    replacements: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]]:
    """Merge overlapping ranges and keep the most specific placeholder."""
    replacements.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    merged: list[tuple[int, int, str]] = []

    for start, end, label in replacements:
        if not merged:
            merged.append((start, end, label))
            continue

        previous_start, previous_end, previous_label = merged[-1]
        if start <= previous_end:
            next_start = min(previous_start, start)
            next_end = max(previous_end, end)
            next_label = (
                label
                if LABEL_PRIORITY[label] > LABEL_PRIORITY[previous_label]
                else previous_label
            )
            merged[-1] = (next_start, next_end, next_label)
            continue

        merged.append((start, end, label))

    return merged


def redact_text(
    text: str,
    nlp_loader: Callable[[], Callable[[str], object]],
) -> str:
    """Replace personal names and contact identifiers with placeholders.

    :param text: Text that may contain personal information.
    :param nlp_loader: Factory that loads the spaCy language model.
    :returns: Text containing only safe redaction placeholders.
    :raises AnonymizationError: When the text cannot be anonymized safely.
    """
    if not isinstance(text, str):
        raise AnonymizationError("Text to anonymize must be a string.")

    try:
        nlp = nlp_loader()
        doc = nlp(text)
    except Exception as exc:
        raise AnonymizationError(
            "The anonymization model could not be loaded."
        ) from exc

    replacements: list[tuple[int, int, str]] = []

    for entity in getattr(doc, "ents", []):
        replacement = ENTITY_LABELS.get(entity.label_)
        if replacement is not None:
            replacements.append(
                (entity.start_char, entity.end_char, replacement)
            )

    for label, pattern in PATTERNS.items():
        for match in re.finditer(pattern, text):
            replacements.append((match.start(), match.end(), label))

    redacted = text
    for start, end, label in reversed(_merge_replacements(replacements)):
        redacted = redacted[:start] + f"[{label}]" + redacted[end:]

    return redacted
