from functools import lru_cache

import spacy

from src.core.preprocessing import AnonymizationError, redact_text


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
    return redact_text(text, _load_nlp)
