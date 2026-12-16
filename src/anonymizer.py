from functools import lru_cache
import re

import spacy


PATTERNS = {
    "RUT": r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b",
    "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "PHONE": r"(?<!\w)(?:\+?56\s?)?9\s?\d{4}\s?\d{4}(?!\w)",
}

ENTITY_LABELS = {
    "PER": "PERSONA",
    "ORG": "ORGANIZACION",
    "LOC": "UBICACION",
}


@lru_cache(maxsize=1)
def _load_nlp():
    return spacy.load("es_core_news_lg")


def anonymize(text: str) -> str:
    """Replace detected personal information in a text with placeholders.

    :param text: Text that may contain personal information.
    :type text: str
    :returns: Text with detected entities and contact details replaced.
    :rtype: str
    """
    replacements = []
    doc = _load_nlp()(text)

    for entity in doc.ents:
        replacement = ENTITY_LABELS.get(entity.label_)
        if replacement is not None:
            replacements.append(
                (entity.start_char, entity.end_char, replacement)
            )

    for label, pattern in PATTERNS.items():
        for match in re.finditer(pattern, text):
            replacements.append((match.start(), match.end(), label))

    for start, end, label in sorted(replacements, reverse=True):
        text = text[:start] + f"[{label}]" + text[end:]

    return text
