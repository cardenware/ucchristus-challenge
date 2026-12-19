"""Domain entities shared by the referral use cases and adapters."""

from dataclasses import dataclass


ALLOWED_SPECIALTIES = (
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
)

ALLOWED_URGENCIES = ("Urgente", "Preferente", "Regular")


@dataclass(frozen=True, slots=True)
class Referral:
    """One referral input record."""

    derivacion_id: str
    text: str
    age_range: str


@dataclass(frozen=True, slots=True)
class LabeledReferral:
    """One labeled referral reference."""

    derivacion_id: str
    specialty: str
    urgency: str
    alarm: bool


@dataclass(frozen=True, slots=True)
class Neighbor:
    """One labeled vector and its cosine similarity."""

    referral_id: str
    specialty: str
    urgency: str
    similarity: float
