"""Central application settings and project path references."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_REFERRALS = PROJECT_ROOT / "06_derivaciones" / "derivaciones.csv"
DEFAULT_LABELS = PROJECT_ROOT / "06_derivaciones" / "etiquetas.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "output" / "salida.csv"
DEFAULT_DATABASE = PROJECT_ROOT / "derivaciones.sqlite"

REVIEW_OUTPUT_NAME = "revision_revisores.csv"
REDACTION_CONFIG = "es_core_news_lg|regex-v2"
URGENCY_RULE_VERSION = "urgency-v2"
SPACY_MODEL = "es_core_news_lg"
OLLAMA_MODEL = "embeddinggemma-2:latest"
OLLAMA_BASE_URL = "http://localhost:11434"
SPECIALTY_KNN_THRESHOLD = 0.90

PRIMARY_OUTPUT_FIELDS = (
    "derivacion_id",
    "especialidad",
    "urgencia",
    "explicacion",
    "confianza",
)

REVIEW_OUTPUT_FIELDS = [
    "derivacion_id",
    "urgencia",
    "requiere_revision",
    "requiere_revision_especialidad",
    "codigo_motivo_especialidad",
    "motivo_especialidad",
    "requiere_revision_urgencia",
    "codigo_motivo_urgencia",
    "motivo_urgencia",
    "requiere_revision_adicional",
    "codigo_motivo_adicional",
    "motivo_adicional",
    "reglas_urgencia",
]

REVIEW_REASON_EXPLANATIONS = {
    "specialty:low_similarity": (
        "Los casos etiquetados más similares no son suficientemente "
        "cercanos; confirme la especialidad propuesta."
    ),
    "specialty:no_clear_specialty_majority": (
        "Los casos similares no coinciden en una mayoría suficiente; "
        "confirme la especialidad propuesta."
    ),
    "specialty:tie": (
        "Hay un empate entre las especialidades sugeridas; confirme "
        "manualmente la especialidad."
    ),
    "specialty:fallback_ambiguous": (
        "Las reglas locales no determinaron claramente la especialidad; "
        "confirme la propuesta."
    ),
    "specialty:additional_keyword": (
        "Una señal adicional orienta la especialidad; confirme la "
        "propuesta y su contexto."
    ),
    "urgency:guide_requires_review": (
        "La guía de urgencia requiere una revisión humana para confirmar "
        "la prioridad propuesta."
    ),
    "other:redaction_failure": (
        "El texto no pudo anonimizarse con seguridad; revise el caso por "
        "un canal protegido."
    ),
}
