"""CSV loaders for referrals and labeled references."""

from dataclasses import dataclass
import csv
from pathlib import Path


ALLOWED_SPECIALTIES = (
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
)

ALLOWED_URGENCIES = ("Urgente", "Preferente", "Regular")


class DataLoadError(ValueError):
    """Raised when challenge CSV data is malformed."""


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


def load_referrals(path: str | Path) -> tuple[Referral, ...]:
    """Load the referral CSV and validate required fields."""
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"derivacion_id", "texto", "edad_rango"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise DataLoadError(
                "derivaciones.csv must contain derivacion_id, texto, and edad_rango."
            )

        referrals: list[Referral] = []
        seen: set[str] = set()
        for row in reader:
            referral_id = row["derivacion_id"].strip()
            text = row["texto"].strip()
            age_range = row["edad_rango"].strip()
            if not referral_id or referral_id in seen:
                raise DataLoadError("Referral IDs must be present and unique.")
            if not text:
                raise DataLoadError(f"Referral {referral_id} has empty text.")
            seen.add(referral_id)
            referrals.append(Referral(referral_id, text, age_range))

    return tuple(referrals)


def load_labels(path: str | Path) -> dict[str, LabeledReferral]:
    """Load and validate the 40 labeled referrals."""
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"derivacion_id", "especialidad", "urgencia", "senal_de_alarma"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise DataLoadError(
                "etiquetas.csv must contain derivacion_id, especialidad, "
                "urgencia, and senal_de_alarma."
            )

        labels: dict[str, LabeledReferral] = {}
        for row in reader:
            referral_id = row["derivacion_id"].strip()
            specialty = row["especialidad"].strip()
            urgency = row["urgencia"].strip()
            alarm = row["senal_de_alarma"].strip().lower() == "si"
            if not referral_id or referral_id in labels:
                raise DataLoadError("Label IDs must be present and unique.")
            if specialty not in ALLOWED_SPECIALTIES:
                raise DataLoadError(f"Unknown specialty for {referral_id}: {specialty}")
            if urgency not in ALLOWED_URGENCIES:
                raise DataLoadError(f"Unknown urgency for {referral_id}: {urgency}")
            labels[referral_id] = LabeledReferral(
                referral_id,
                specialty,
                urgency,
                alarm,
            )

    return labels
