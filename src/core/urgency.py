"""Canonical medical-referral urgency rules and fallback classification."""

from dataclasses import dataclass
import re


ALLOWED_SPECIALTIES = (
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
)

NEGATION_MARKERS = (
    "sin",
    "no tiene",
    "niega",
    "negó",
    "ausente",
    "ningún",
    "ninguna",
    "no presenta",
    "descartado",
    "descartar",
    "se descarta",
    "se descartó",
    "descarta",
)

SPECIALTY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Traumatología": (
        "fractura",
        "rodilla",
        "hombro",
        "cadera",
        "esguince",
        "traumat",
        "postoperatorio ortopédico",
    ),
    "Cardiología": (
        "dolor de pecho",
        "palpitaciones",
        "hipertensión",
        "desmayo",
        "cardíaco",
        "corazón",
    ),
    "Dermatología": (
        "piel",
        "dermat",
        "lunar",
        "erupción",
        "ampolla",
        "verruga",
    ),
    "Gastroenterología": (
        "abdominal",
        "vómito",
        "tragar",
        "sangrado digestivo",
        "disfagia",
        "deglución",
        "hepático",
        "digestivo",
    ),
    "Salud mental": (
        "suicidio",
        "ansiedad",
        "depresión",
        "estrés",
        "salud mental",
        "autoagresión",
    ),
}


@dataclass(frozen=True, slots=True)
class UrgencyRule:
    """One deterministic rule derived from the supplied urgency guide."""

    rule_id: str
    positive_signals: tuple[str, ...]
    required_signals: int
    urgency: str
    requires_review: bool


CANONICAL_URGENCY_RULES: tuple[UrgencyRule, ...] = (
    UrgencyRule(
        "U-01",
        ("dolor de pecho opresivo", "falta de aire", "sudoración", "náuseas", "desmayo"),
        2,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-02",
        ("desmayo", "palpitaciones"),
        2,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-03",
        (
            "vómitos con sangre",
            "hematemesis",
            "sangrado digestivo",
            "deposiciones negras",
            "melena",
        ),
        1,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-04",
        ("pérdida de fuerza", "pérdida de esfínteres", "compromiso de esfínteres", "incontinencia"),
        2,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-05",
        ("fractura expuesta",),
        1,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-06",
        ("ideas de quitarse la vida", "ideas de suicidio", "plan"),
        2,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "U-07",
        ("erupción extensa", "fiebre", "ampollas en mucosas"),
        3,
        "Urgente",
        True,
    ),
    UrgencyRule(
        "P-01",
        ("dolor persistente", "no mejora con tratamiento"),
        2,
        "Preferente",
        False,
    ),
    UrgencyRule(
        "P-02",
        ("lunar que cambia", "cambio de lunar", "lunar en crecimiento"),
        1,
        "Preferente",
        False,
    ),
    UrgencyRule(
        "P-03",
        ("baja de peso sin causa", "pérdida de peso sin causa"),
        1,
        "Preferente",
        False,
    ),
    UrgencyRule(
        "P-04",
        ("dificultad progresiva para tragar", "disfagia progresiva"),
        1,
        "Preferente",
        False,
    ),
    UrgencyRule(
        "P-05",
        ("hipertensión sin control", "hipertensión no controlada"),
        1,
        "Preferente",
        False,
    ),
    UrgencyRule(
        "R-01",
        ("control de rutina", "control anual", "tamizaje", "certificado", "condición estable"),
        1,
        "Regular",
        False,
    ),
    UrgencyRule(
        "R-02",
        ("síntomas leves", "sin síntomas", "consulta sin síntomas de alarma"),
        1,
        "Regular",
        False,
    ),
)


@dataclass(frozen=True, slots=True)
class UrgencyDecision:
    """The guide-only urgency result and provenance."""

    urgency: str
    matched_rule_ids: tuple[str, ...]
    negated_signals: tuple[str, ...]
    requires_review: bool


@dataclass(frozen=True, slots=True)
class FallbackDecision:
    """Deterministic fallback classification."""

    specialty: str
    urgency: str
    matched_rule_ids: tuple[str, ...]
    specialty_requires_review: bool
    urgency_requires_review: bool

    @property
    def requires_review(self) -> bool:
        """Return whether either fallback dimension needs human review."""
        return (
            self.specialty_requires_review
            or self.urgency_requires_review
        )


def _word_spans(text: str) -> list[tuple[str, int, int]]:
    return [
        (match.group(0).lower(), match.start(), match.end())
        for match in re.finditer(r"\S+", text.lower())
    ]


def _is_negated(text: str, start: int, end: int, window_words: int = 8) -> bool:
    """Check an eight-word window or a syntactically linked negative clause."""
    lowered = text.lower()
    signal = lowered[start:end].strip()

    if signal in {
        "sin síntomas",
        "sin dolor de pecho",
        "sin falta de aire",
        "consulta sin síntomas de alarma",
    }:
        return False

    clause_start = max(
        lowered.rfind(".", 0, start),
        lowered.rfind(";", 0, start),
        lowered.rfind(",", 0, start),
        lowered.rfind("\n", 0, start),
    ) + 1
    clause_end = min(
        [
            position
            for position in (
                lowered.find(".", end),
                lowered.find(";", end),
                lowered.find(",", end),
                lowered.find("\n", end),
            )
            if position >= 0
        ]
        or [len(lowered)]
    )
    clause = lowered[clause_start:clause_end]
    signal_offset = max(0, start - clause_start)
    prefix = " ".join(clause[:signal_offset].split()[-window_words:])
    suffix = " ".join(clause[signal_offset + len(signal):].split()[:window_words])

    for marker in NEGATION_MARKERS:
        if re.search(rf"\b{re.escape(marker)}\b", prefix, re.IGNORECASE):
            if marker != "descartado" or "descartar" not in prefix:
                return True

    if re.search(r"\bdescartar\b", f"{prefix} {signal} {suffix}", re.IGNORECASE):
        return True

    words = _word_spans(lowered)
    if not words:
        return False

    for _, word_start, word_end in words:
        if word_start <= end and word_end >= start:
            continue

    return False


def _signal_matches(text: str, signal: str) -> list[tuple[int, int]]:
    return [
        (match.start(), match.end())
        for match in re.finditer(re.escape(signal), text.lower())
    ]


def evaluate_urgency(text: str) -> UrgencyDecision:
    """Evaluate the canonical urgency guide deterministically."""
    matched: list[str] = []
    negated: list[str] = []
    urgency_levels: set[str] = set()

    lowered = text.lower()
    for rule in CANONICAL_URGENCY_RULES:
        positive_matches = 0
        for signal in rule.positive_signals:
            matches = _signal_matches(lowered, signal)
            if not matches:
                continue
            if all(_is_negated(lowered, start, end) for start, end in matches):
                negated.append(signal)
                continue
            positive_matches += 1

        if positive_matches >= rule.required_signals:
            matched.append(rule.rule_id)
            urgency_levels.add(rule.urgency)

    urgent_matched = [rule_id for rule_id in matched if rule_id.startswith("U-")]
    preferent_matched = [rule_id for rule_id in matched if rule_id.startswith("P-")]
    regular_matched = [rule_id for rule_id in matched if rule_id.startswith("R-")]

    if urgent_matched:
        urgency = "Urgente"
        requires_review = True
    elif preferent_matched and not regular_matched:
        urgency = "Preferente"
        requires_review = False
    elif regular_matched and not preferent_matched and not urgent_matched:
        urgency = "Regular"
        requires_review = False
    else:
        urgency = "Revisión humana"
        requires_review = True

    if len(urgency_levels) > 1:
        urgency = "Revisión humana"
        requires_review = True

    return UrgencyDecision(
        urgency=urgency,
        matched_rule_ids=tuple(matched),
        negated_signals=tuple(sorted(set(negated))),
        requires_review=requires_review,
    )


def combine_guide_and_semantic(
    guide: UrgencyDecision,
    semantic_urgency: str | None,
) -> tuple[str, bool]:
    """Combine guide urgency with optional semantic urgency evidence."""
    if guide.urgency == "Urgente":
        return "Urgente", True
    if guide.urgency == "Preferente":
        if semantic_urgency == "Urgente":
            return "Preferente", True
        return "Preferente", False
    if guide.urgency == "Regular":
        if semantic_urgency in {"Urgente", "Preferente"}:
            return "Revisión humana", True
        return "Regular", False
    return "Revisión humana", True


def fallback_specialty(
    text: str,
    *,
    additional_keywords: dict[str, tuple[str, ...]] | None = None,
) -> str:
    """Map redacted text to one specialty using deterministic keywords."""
    lowered = text.lower()

    def has_positive_match(keyword: str) -> bool:
        for match in re.finditer(re.escape(keyword), lowered):
            if not _is_negated(lowered, match.start(), match.end()):
                return True
        return False

    explicit_otra = (
        "bocio",
        "tiroides",
        "tiroideo",
        "endocrino",
        "endocrinología",
        "otra especialidad",
        "inmunología",
        "otorrino",
    )

    if any(has_positive_match(keyword) for keyword in explicit_otra):
        return "Otra"

    matches: set[str] = set()

    for specialty in ALLOWED_SPECIALTIES:
        keywords = SPECIALTY_KEYWORDS.get(specialty, ())
        if additional_keywords is not None:
            keywords += additional_keywords.get(specialty, ())
        if any(has_positive_match(keyword) for keyword in keywords):
            matches.add(specialty)

    if len(matches) == 1:
        return next(iter(matches))

    if len(matches) > 1:
        return "Revisión humana"

    if any(
        has_positive_match(phrase)
        for phrase in (
            "control de rutina",
            "control anual",
            "tamizaje",
            "certificado",
            "condición estable",
            "sin síntomas",
        )
    ):
        return "Otra"

    return "Revisión humana"


def evaluate_fallback(text: str) -> FallbackDecision:
    """Apply the deterministic Ollama-failure fallback."""
    guide = evaluate_urgency(text)
    urgency = guide.urgency
    specialty = fallback_specialty(text)
    ambiguous_specialty = specialty == "Revisión humana"
    if ambiguous_specialty:
        specialty = "Otra"

    return FallbackDecision(
        specialty=specialty,
        urgency=urgency,
        matched_rule_ids=guide.matched_rule_ids,
        specialty_requires_review=ambiguous_specialty,
        urgency_requires_review=guide.requires_review,
    )
