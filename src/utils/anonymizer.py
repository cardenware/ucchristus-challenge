"""Public personal-data anonymization utility."""

from functools import lru_cache

import spacy

from src.config.settings import SPACY_MODEL
from src.core.preprocessing import AnonymizationError, redact_text


@lru_cache(maxsize=1)
def _load_nlp():
    return spacy.load(SPACY_MODEL)


def anonymize(text: str) -> str:
    """Replace detected personal information with safe placeholders."""
    return redact_text(text, _load_nlp)


__all__ = ["AnonymizationError", "anonymize"]
