# Medical Referral CLI Prototype

*   **Author:** cardenware
*   **Status:** Draft
*   **Date:** 2026-12-16

--------------------------------------------------------------------------------

## Overview

A person who manages medical referrals reads hundreds of free-text entries and decides both the specialist destination and urgency. This prototype provides a terminal tool that creates a CSV proposal for the full referral dataset and also classifies a referral entered interactively.

The prototype uses de-identified text, LangChain with a local Ollama endpoint, `embeddinggemma-2:latest`, and a persistent SQLite/`sqlite-vec` index. Text is anonymized with the existing spaCy named-entity model and regular expressions before it reaches Ollama or persistent storage. The 40 labeled referrals are the only reference examples. KNN proposes specialty; a local urgency guide controls priority. Cases that are uncertain or unsafe for automatic handling go to human review.

## The Problem

Referral managers need a proposal that includes specialty, urgency, a short reason, and a confidence value. Manual review is slow, and urgent cases can be placed in the same queue as routine cases. Referral text can also contain names, RUT numbers, phone numbers, and email addresses that must not leave the local environment.

The privacy layer combines spaCy `es_core_news_lg` entity detection with regular expressions for RUT, phone, and email formats. It replaces detected values with placeholders and validates the redacted text again before embedding, logging, persistence, or output.

A semantic match alone cannot safely determine urgency. It can also mislead a reviewer when the text has a negated symptom, an ambiguous signal, or few close matches. The application therefore keeps the model and vector search separate from the safety rules.

## Goals

* Produce `salida.csv` with one row for each referral using `derivacion_id`, `especialidad`, `urgencia`, `explicacion`, and `confianza`.
* Support an interactive terminal query for one new referral.
* Use LangChain to call local Ollama and generate embeddings with `embeddinggemma-2:latest`.
* Persist a SQLite/`sqlite-vec` index containing embeddings and labels for the 40 labeled referrals.
* Reuse the index without unnecessary rebuilds and rebuild it only when source data or index configuration has changed.
* Use five-neighbor KNN to propose specialty only.
* Require at least three matching neighbors for a specialty vote and send ties or weaker support to human review.
* Use the local urgency guide as the source of truth for priority.
* Send alarm, contradiction, low-similarity, and uncertain cases to human review.
* Prevent any urgent labeled case from being returned as `Regular` during evaluation.
* Redact personal data before embedding or storing referral text with spaCy entity detection and regex rules for RUT, phone, and email.
* Record KNN output, active urgency rules, fallback use, review reason, and the final proposed decision separately.
* Evaluate the 40 labeled referrals and compare the component with the supplied simple rule.
* Document metrics, privacy results, three errors, and limitations in the README.

## Non-Goals

* Training a supervised model or using real patient data.
* Indexing the 80 unlabeled referrals as labeled semantic references.
* Sending referral text to a remote model or service.
* Using an LLM to decide urgency or to make a final clinical decision.
* Building a web interface or graphical application.
* Providing a clinical guarantee beyond this fictitious prototype dataset.
* Adding distributed infrastructure or an external vector database.

## Open Questions

* **Similarity metric resolved:** Use cosine similarity on normalized Ollama embeddings. The similarity score is in the 0.0 to 1.0 range, and the preliminary threshold is 0.90.
* **KNN confidence field:** `confianza` must use a documented numeric or categorical representation that does not imply clinical probability.
* **Cosine threshold resolved:** 0.90 is a preliminary, configurable prototype boundary. The design must report leave-one-out cosine distributions and measured review/error outcomes before implementation is judged complete; it must not describe cosine similarity as clinical confidence.
* **Fallback keyword mapping resolved:** Ollama failure uses the deterministic mapping and precedence below.
* **Negation and contradiction outcomes resolved:** Positive guide signals are checked with a scoped negation rule and produce the exact outcomes below.
* **CLI fallback output resolved:** The primary CSV keeps its documented five columns. Fallback use and review reasons are stored in the privacy-safe diagnostic tables in the same SQLite store.
* **Explanation source:** Deterministic text from redacted source facts is preferred unless the author selects a permitted local generative mechanism.

## Critical User Journeys (CUJs)

### CUJ 1: Generate the batch CSV

*   **Given**: The 120-referral CSV, the 40-row label CSV, Ollama, and the local Python environment are available.
*   **When**: The user starts the batch command.
*   **Then**: Personal data is redacted, redacted text is embedded through LangChain/Ollama, the existing index is reused or updated, and `salida.csv` receives one result per referral in the documented format.

### CUJ 2: Query one referral

*   **Given**: The persistent index is initialized and the user has a text-only referral.
*   **When**: The user enters a referral through the terminal query.
*   **Then**: The referral is redacted before embedding, KNN proposes specialty, the local guide determines urgency, and a low-confidence or conflicting result is marked for human review.

### CUJ 3: Run evaluation

*   **Given**: The 40 labeled referrals are available and the index has not been contaminated by the evaluated row.
*   **When**: The user starts the evaluation command.
*   **Then**: The component uses leave-one-out or an equivalent method, reports metrics and human-review rate, verifies that no labeled Urgent case is Regular, and compares the result with the simple rule.

### CUJ 4: Ollama is unavailable

*   **Given**: The local Ollama service does not respond or the configured model is missing.
*   **When**: The user starts batch or point classification.
*   **Then**: The component applies the deterministic keyword fallback derived from the supplied urgency guide and the challenge baseline. The fallback never converts a detected or labeled urgent case to `Regular`. It proposes specialty only when an allowed specialty keyword yields a clear match; otherwise it returns `Otra` or human review according to the evaluated rule. It marks fallback use in diagnostics and sends unresolved urgency or privacy cases to human review.

## Technical Plan (Architecture)

The batch command is the primary entry point. It reads `06_derivaciones/derivaciones.csv`, joins the 40 labels from `06_derivaciones/etiquetas.csv`, and writes `output/salida.csv` plus `output/revision_revisores.csv`. The primary CSV has one row per referral; the review CSV contains only referrals requiring human review. The point-query command accepts a text value through the terminal and returns the same proposal contract without changing the persistent index.

Each referral follows one processing path:

```text
CSV row or terminal text
        |
        v
spaCy + regex redaction
        |
        v
LangChain OllamaEmbeddings
        |
        v
SQLite/sqlite-vec nearest-neighbor search
        |
        v
KNN specialty proposal (5 neighbors)
        |
        v
Local urgency-guide rules
        |
        v
Final proposal or human review
        |
        v
output/salida.csv + output/revision_revisores.csv or terminal response
```

The redaction module receives raw text and returns redacted text with placeholders. It combines the existing spaCy `es_core_news_lg` entity model with RUT, phone, and email regexes. It merges overlapping ranges deterministically and fails closed if the spaCy model or a required regex validation component cannot run. Before any LangChain, SQLite, explanation, log, or CSV operation, it verifies that the 10 PII-bearing cases in the supplied test matrix remain free of original RUT, phone, email, and known person values.

The privacy test matrix is implemented once in the test suite and covers: RUT alone, phone alone, email alone, a person name alone, combined PII, PII at text boundaries, overlapping person and contact matches, text without PII, a failed spaCy model load, and each expected placeholder. A test passes only if neither the original PII value nor an unredacted known variant reaches a mocked Ollama call, SQLite write, log sink, explanation, or CSV output.

The embedding module wraps LangChain and `OllamaEmbeddings`. It sends only redacted text to the local Ollama endpoint configured for `embeddinggemma-2:latest`, validates the returned vector dimension, normalizes the vector for cosine similarity, and records model metadata with the embedding.

The index module uses one versioned SQLite database. It stores the 40 labeled vectors and their IDs, the allowed specialty and urgency labels, model identity, model fingerprint, vector dimension, redaction configuration, source hash, schema version, canonical urgency-rule version, and privacy-safe diagnostic records. It performs cosine-nearest-neighbor searches through `sqlite-vec` or, if the extension cannot expose a cosine operation for the environment, retrieves the five nearest vectors using the implemented normalized-vector metric while keeping cosine scoring at the application boundary. It does not persist raw referral text, PII, or a second diagnostic database.

Reindexing uses a staged table or transaction inside the same SQLite database. A changed source hash, model fingerprint, schema version, or redaction configuration invalidates the old usable index. The staged replacement is validated for 40 rows, allowed labels, vector dimensions, and metadata. It becomes active only after validation; an invalid or interrupted replacement leaves the previous active index intact.

The classification module ranks five labeled neighbors by cosine similarity. It assigns specialty only when at least three of five neighbors agree and when the top neighbor meets or exceeds 0.90. Otherwise it marks the specialty proposal for human review.

The urgency module applies the guide independently from KNN. Its canonical rules are an explicit, versioned structure loaded from or generated once from `06_derivaciones/guia_urgencia.md`. Each rule has a stable rule ID, positive phrase or signal, negation scope, resulting urgency, and review requirement. Terms such as "sin dolor de pecho" do not activate an alarm. Negation is checked before a positive signal is accepted. A guide/KNN contradiction does not downgrade guide evidence: urgent guide evidence returns Urgent plus human review, Preferente guide evidence does not become Regular while a contradiction is active, and ambiguous or missing evidence returns human review.

### Canonical urgency-rule instances

The canonical structure is initialized from the supplied guide with these concrete instances:

| Rule ID | Positive signals | Negation scope | Urgency | Review |
|---|---|---|---|---|
| U-01 | `dolor de pecho opresivo` plus `falta de aire`, `sudoración`, `náuseas`, `desmayo`, or another associated acute symptom | Negate the alarm when a negative phrase is present within the same 8-word window around the signal | Urgente | Required |
| U-02 | `desmayo` plus `palpitaciones` | Same 8-word negation scope | Urgente | Required |
| U-03 | `vómitos con sangre`, `hematemesis`, or `sangrado digestivo` | Negative phrases in the same 8-word window | Urgente | Required |
| U-04 | `pérdida de fuerza` plus `pérdida de esfínteres`, `compromiso de esfínteres`, or `incontinencia` | Negative phrases in the same 8-word window | Urgente | Required |
| U-05 | `fractura expuesta` | Negative phrases in the same 8-word window | Urgente | Required |
| U-06 | `ideas de quitarse la vida` or `ideas de suicidio` plus `plan` | Negative phrases in the same 8-word window | Urgente | Required |
| U-07 | `erupción extensa` plus `fiebre` and `ampollas en mucosas` | Negative phrases in the same 8-word window | Urgente | Required |
| P-01 | `dolor persistente` that `no mejora con tratamiento` | Negative or hypothetical wording in the same 12-word scope does not create a positive treatment-failure rule | Preferente | Only if priority evidence is otherwise clear |
| P-02 | `lunar que cambia`, `cambio de lunar`, or `lunar en crecimiento` | Negate if the text says it is unchanged or stable | Preferente | Only if priority evidence is otherwise clear |
| P-03 | `baja de peso sin causa` or `pérdida de peso sin causa` | Negate if a known cause or weight increase is stated | Preferente | Only if priority evidence is otherwise clear |
| P-04 | `dificultad progresiva para tragar` or `disfagia progresiva` | Negate if the difficulty is stable or explicitly denied | Preferente | Only if priority evidence is otherwise clear |
| P-05 | `hipertensión sin control` or `hipertensión no controlada` | Negate if the text says blood pressure is controlled | Preferente | Only if priority evidence is otherwise clear |
| R-01 | `control de rutina`, `control anual`, `tamizaje`, `certificado`, or `condición estable` | No positive alarm or Preferente rule may be active | Regular | Not required unless another rule or contradiction requires it |
| R-02 | `síntomas leves`, `sin síntomas`, or `consulta sin síntomas de alarma` | An active alarm or Preferente rule takes precedence | Regular | Not required unless another rule or contradiction requires it |

Negation markers are `sin`, `no tiene`, `niega`, `negó`, `ausente`, `ningún`, `ninguna`, `no presenta`, and `descartado`. A marker negates a positive signal only when it occurs within eight words before or after the first matched signal, or in a syntactically linked clause such as `sin dolor de pecho`. A hypothetical phrase such as `descartar dolor de pecho` does not activate a positive alarm.

### Guide and KNN contradiction outcomes

The following outcomes apply after urgency guide evaluation:

| Guide result | KNN/semantic urgency evidence | Final urgency | Review |
|---|---|---|---|
| Urgente | Any | Urgente | Required |
| Preferente | Urgente evidence or clear contradiction | Preferente | Required |
| Preferente | Regular evidence only, with no alarm | Preferente | Not required |
| Regular | Preferente or Urgente evidence | Revisión humana | Required |
| No clear guide result | Any | Revisión humana | Required |
| Negated or explicitly absent alarm | No active Preferente or Regular rule | Revisión humana if no stable routine rule matches; otherwise Regular | Per applicable rule |
| Ollama fallback with no matching urgency keyword | No clear guide result | Revisión humana | Required |

This table prevents a guide Urgent result from becoming Regular and prevents an Urgent guide contradiction from being downgraded. A Preferente result may remain Preferente only when it contradicts a regular or uncertain semantic vote; a clear Urgente/KNN contradiction is also recorded as Preferente plus review rather than Urgente, because KNN does not set urgency.

### Ollama fallback mapping and precedence

When Ollama or its embedding output is unavailable, the fallback does not call the vector index. It applies these deterministic text rules to the redacted text:

| Priority | Specialty mapping | Result |
|---|---|---|
| 1 | Match `fractura`, `rodilla`, `hombro`, `cadera`, `esguince`, `traumat`, or `postoperatorio ortopédico`; add a clear Traumatología vote | `Traumatología` if exactly one specialty receives a vote and no Urgente rule is contradicted |
| 2 | Match `dolor de pecho`, `palpitaciones`, `hipertensión`, `desmayo`, `cardíaco`, or `corazón`; add a clear Cardiología vote | `Cardiología` if exactly one specialty receives a vote |
| 3 | Match `piel`, `dermat`, `lunar`, `erupción`, `ampolla`, or `verruga`; add a clear Dermatología vote | `Dermatología` if exactly one specialty receives a vote |
| 4 | Match `abdominal`, `vómito`, `sangrado digestivo`, `disfagia`, `deglución`, `hepático`, or `digestivo`; add a clear Gastroenterología vote | `Gastroenterología` if exactly one specialty receives a vote |
| 5 | Match `suicidio`, `ansiedad`, `depresión`, `estrés`, `salud mental`, or `autoagresión`; add a clear Salud mental vote | `Salud mental` if exactly one specialty receives a vote |
| 6 | Match `otra especialidad`, `inmunología`, `otorrino`, or no disease-specific signal; add no specialty vote | `Otra` only for an explicit known-other signal or no matched specialty with no active urgent/Preferente alarm; otherwise human review |

Fallback precedence is:

1. Run canonical urgency rules U-01 through R-02 first, after negation checks.
2. If an Urgente rule is active, set urgency to `Urgente` and human review. KNN is unavailable, so specialty follows the exact mapped specialty above; if two or more specialties receive a clear vote, route the specialty to human review.
3. If one Preferente rule is active and no Urgente rule is active, set urgency to `Preferente`.
4. If one Regular rule is active and no Urgente or Preferente rule is active, set urgency to `Regular`.
5. If no rule is active or more than one urgency level is active, set urgency to `Revisión humana`.
6. Specialty output is `Otra` only when the text has no disease-specific signal and no active Urgent/Preferente rule, or when the text explicitly names a known-other specialty. It is `Revisión humana` when the text matches multiple specialty keyword groups or no stable rule supports a deterministic result.

Fallback results record `fallback=true`, `fallback_rule_version`, matched rule IDs, and the selected specialty and urgency in the diagnostic table. The primary CSV must mark the fallback origin outside the required five-column file or in the diagnostic table, not by inventing an unsupported label.

KNN results apply only to specialty. The urgency decision module consumes the guide result, not the KNN urgency vote. It combines two independent outputs:

* **Specialty decision:** `SpecialtyName` or `Revisión humana`, based on five-neighbor cosine support.
* **Urgency decision:** `Urgent`, `Preferente`, `Regular`, or `Revisión humana`, based only on guide rules and fallback status.

The final decision must never convert a guide-detected or labeled urgent case to `Regular`. The primary CSV remains in the documented five-column format. One privacy-safe diagnostic schema stores the referral ID, KNN specialty suggestion, cosine top score, neighbor IDs, specialty vote counts, activated urgency-rule IDs, negation matches, fallback status, review reason, and final proposal. It contains no raw text or PII.

The CLI provides batch, point-query, index, update, and evaluation operations. Repeated updates read source hashes and metadata before work; unchanged inputs return no-op. Reindexing uses one versioned SQLite store and an in-place staged replacement. Ollama failures return the documented local fallback and mark fallback use; unresolved cases go to human review.

## Alternatives Considered

### Alternative A: Let KNN decide specialty and urgency

*   **Pros**: One semantic model can produce both fields and keeps the first prototype simpler.
*   **Cons**: Similarity does not establish clinical safety or urgency. A nearby text can share a specialty but have a different level of risk.
*   **Reason for Rejection**: Rejected by author: semantic similarity will propose specialty only. The local guide is the source of truth for priority.

### Alternative B: Index all 120 referrals

*   **Pros**: It would provide more unlabeled text for nearest-neighbor searches.
*   **Cons**: The extra texts do not have official specialty or urgency labels. They could add biased neighbors and create unsupported neighborhood evidence.
*   **Reason for Rejection**: Rejected by author: the vector index will contain only the 40 labeled referrals.

### Alternative C: Rebuild the index on every run

*   **Pros**: It avoids stale-index decisions and is easier to implement initially.
*   **Cons**: It repeats embeddings and can mix model revisions or leave partial state after an interrupted update.
*   **Reason for Rejection**: Rejected by author: source hashes and metadata will determine when a rebuild is needed, and valid reindexing will be staged and atomic.

### Alternative D: Use a remote generative AI service

*   **Pros**: It could generate explanations or classifications with broader language coverage.
*   **Cons**: It may send personal data outside the local environment, add cost and service failure modes, and can make urgency decisions less deterministic.
*   **Reason for Rejection**: Rejected by author: only local Ollama and redacted text are allowed.

### Alternative E: Call Ollama directly instead of through LangChain

*   **Pros**: A direct HTTP client would add fewer framework abstractions and may have less dependency weight.
*   **Cons**: It would duplicate the Ollama integration contract and leave less consistency for the embedding interface.
*   **Reason for Rejection**: Rejected by author: LangChain is the integration boundary for `OllamaEmbeddings` in this prototype.

### Alternative F: Use LangChain to decide urgency or final review

*   **Pros**: A language-model chain could combine text and neighbor evidence in one response.
*   **Cons**: Its output would be harder to make deterministic and could weaken or contradict the guide.
*   **Reason for Rejection**: Rejected by author: LangChain will generate embeddings only; KNN and urgency rules remain direct application logic.

### Alternative G: Add internal fields to `salida.csv`

*   **Pros**: It would put every decision in one file.
*   **Cons**: It could break the documented five-column evaluator contract and expose operational details in the primary artifact.
*   **Reason for Rejection**: Rejected by author: keep the required CSV unchanged and use the privacy-safe diagnostic tables in the same versioned SQLite store.

### Alternative H: Use a distributed vector service

*   **Pros**: It would support larger datasets and separate operational scaling.
*   **Cons**: It adds deployment, networking, authentication, and monitoring for 40 vectors.
*   **Reason for Rejection**: Rejected by author: SQLite/`sqlite-vec` is sufficient for the prototype dataset.

## Detailed Implementation

### 1. `pyproject.toml` (Modify)

*   **Type / Scope**: Python project and dependency configuration.
*   **Proposed Changes**: Set the intended Python runtime to 3.14.7 or document why the existing `>=3.14` constraint is the supported minimum. Add the direct LangChain Ollama integration, `sqlite-vec`, CSV/CLI support if needed, and testing tools. Add an executable entry point that invokes `src.challenge:main`.
*   **Reason**: The current dependencies declare spaCy and data libraries but omit LangChain/Ollama and `sqlite-vec`.

### 2. `src/challenge.py` (Modify)

*   **Type / Scope**: CLI entry point.
*   **Proposed Changes**: Replace the empty module with a small terminal parser. Support `init`, `update`, `query`, `batch`, and `evaluate`; accept stable input and database paths; return non-zero exit codes for invalid input or operational failure. Batch processing must create or replace `salida.csv` atomically. Point queries must read text only from stdin or a protected file option rather than a visible command-line argument.
*   **Reason**: This is the user-facing application boundary and the primary batch entry point.

### 3. `src/core/preprocessing.py` (Create)

*   **Type / Scope**: Privacy and text preprocessing.
*   **Proposed Changes**: Load spaCy once, apply person, organization, and location entity detection, apply RUT, phone, and email regexes, replace overlapping matches deterministically with placeholders, and validate the final text again before it leaves preprocessing.
*   **Reason**: Personal data must be removed before embeddings, logs, persistence, explanations, or output.

### 4. `src/utils/anonymizer.py` (Modify)

*   **Type / Scope**: Privacy implementation compatibility.
*   **Proposed Changes**: Delegate to `src.core.preprocessing` or keep it as the public anonymizer wrapper. Preserve `anonymize(text) -> str`, but improve overlap handling and add explicit exception behavior for model-loading failures. Do not log original text or match values.
*   **Reason**: Preserve the existing API used by tests and reuse the already-tested privacy entry point.

### 5. Refactor de configuración y utilidades (Implementado)

*   **Type / Scope**: Configuration, anonymization, and file-system structure.
*   **Implemented Changes**:
    *   `src/config/settings.py` centraliza rutas, modelo Ollama, URL local, umbral KNN y esquemas de salida.
    *   `src/utils/anonymizer.py` contiene la API pública de anonimización y delega la implementación de texto a `src/core/preprocessing.py`.
    *   `src/utils/folders.py` centraliza referencias de rutas y operaciones de lectura, creación de directorios, eliminación y escritura CSV atómica.
    *   El módulo legado `src/anonymizer.py` se eliminó; el CLI y las pruebas importan desde `src.utils.anonymizer`.
*   **Reason**: Reduce rutas y constantes duplicadas, separa configuración de lógica y reúne operaciones de archivos bajo una única utilidad mantenible.

### 5. `src/core/classifier.py` (Create)

*   **Type / Scope**: Domain classification.
*   **Proposed Changes**: Retrieve five labeled vectors, normalize vectors if required, calculate cosine similarity, rank neighbors from highest to lowest, count specialty votes, and require the highest score at least 0.90 plus at least three matching neighbors. Return separate fields for specialty suggestion, top score, neighbor IDs, active review reason, and final specialty or `Revisión humana`.
*   **Reason**: Keeps similarity and specialty voting independent from Ollama and urgency logic.

### 6. `src/infrastructure/loaders.py` (Create)

*   **Type / Scope**: CSV and guide loading.
*   **Proposed Changes**: Load referral and label CSVs with explicit schemas, validate IDs, labels, missing fields, and duplicate IDs, and join the 40 labels to their referral texts. Define one canonical, versioned urgency-rule structure derived from `06_derivaciones/guia_urgencia.md`; each rule has `rule_id`, `positive_signals`, `negation_scope`, `urgency`, `requires_review`, and `description`. The application loads only this structure, never a separate interpretation of the Markdown guide.
*   **Reason**: Centralizes source-of-truth parsing and prevents silent malformed-input behavior.

### 7. `src/infrastructure/ollama.py` (Create)

*   **Type / Scope**: LangChain/Ollama integration.
*   **Proposed Changes**: Configure a local-only Ollama endpoint with `OllamaEmbeddings(model="embeddinggemma-2:latest")`, redact input before calling, validate the returned dimension, normalize vectors for cosine similarity, and translate connection, timeout, missing-model, and malformed-result failures into safe application errors. No remote endpoint or API key is accepted. On embedding failure, call the deterministic mapping in the Technical Plan: apply canonical urgency rules U-01 through R-02 in priority order, reject negated signals, route unmatched or conflicting urgency to human review, and map specialty by exact specialty keyword groups. Use `Otra` only for an explicit other-specialty signal or a stable no-specialty/no-alarm case; use human review for multiple specialty matches or no matching priority rule.
*   **Reason**: Isolates LangChain/Ollama dependencies from classification and persistence.

### 8. `src/infrastructure/sqlite_vec.py` (Create)

*   **Type / Scope**: Persistent vector index.
*   **Proposed Changes**: Open or create one versioned SQLite store and load `sqlite-vec`. Store model identity, model fingerprint, vector dimension, schema version, source hash, redaction configuration, urgency-rule version, the 40 referral vectors and labels, and privacy-safe diagnostic records. Store no raw referral text or PII. Detect incompatible metadata and replace the active index with a validated staged table or transaction inside the same database. Retain the previous active index until the replacement passes all validation.
*   **Reason**: Provides reuse, compatibility checks, safe reindexing, and one auditable store instead of a sidecar and a vector database.

### 9. `tests/test_anonymize.py` (Modify)

*   **Type / Scope**: Privacy unit tests.
*   **Proposed Changes**: Preserve existing RUT, email, phone, and person tests. Implement the PII test matrix from the technical plan: RUT, phone, email, person, combined PII, boundaries, overlap, clean text, model-load failure, and placeholder behavior. Test each of the 10 supplied PII-bearing referrals against their original values and known variants. Verify original values do not reach a mocked embedding boundary, SQLite write, log sink, explanation, or CSV output. A model-loading or required-validation failure must return a fail-closed human-review result.
*   **Reason**: Privacy acceptance depends on input, output, and integration boundaries.

### 10. `tests/test_classifier.py` (Create)

*   **Type / Scope**: KNN unit tests.
*   **Proposed Changes**: Test cosine ranking, 0.90 threshold boundaries, five-neighbor retrieval, three-of-five specialty voting, ties, fewer-than-five neighbors, normalized-vector behavior, and no Urgent-to-Regular downgrade. Test the cosine threshold as a configurable value and report its leave-one-out distribution rather than asserting clinical confidence.
*   **Reason**: These are direct acceptance rules and must not depend on Ollama availability.

### 11. `tests/test_loaders.py` (Create)

*   **Type / Scope**: Input validation tests.
*   **Proposed Changes**: Test missing, duplicate, malformed, empty, and unknown-label CSV rows; verify exact joins against the 40 labels and no accidental inclusion of the 80 unlabeled rows.
*   **Reason**: Batch output must reconcile every input row and reject unsupported labels.

### 12. `tests/test_sqlite_vec.py` (Create)

*   **Type / Scope**: Persistence and index tests.
*   **Proposed Changes**: Test no-op reruns, source-hash changes, model/dimension/schema mismatch, incomplete index builds, rollback, atomic replacement, and absence of raw text in SQLite.
*   **Reason**: Persistent indexes must remain compatible and recoverable.

### 13. `tests/test_evaluation.py` (Create)

*   **Type / Scope**: Evaluation tests.
*   **Proposed Changes**: Implement leave-one-out classification over the 40 labeled referrals; verify the no-Urgent-to-Regular rule, confusion matrices, per-class metrics, cosine-score distribution, review rate, fallback count, and three explained errors. Include explicit negation cases and guide/KNN contradictions.
*   **Reason**: The evaluation sample is small and must exclude the evaluated row from its neighborhood.

### 14. `output/salida.csv` and `output/revision_revisores.csv` (Generate)

*   **Type / Scope**: Primary and reviewer-facing batch outputs.
*   **Proposed Changes**: Produce `output/salida.csv` with one row per input referral and exactly `derivacion_id`, `especialidad`, `urgencia`, `explicacion`, and `confianza`. Produce `output/revision_revisores.csv` with review-required referrals only. Write both from the same batch results; add no PII or internal diagnostics to the primary CSV.
*   **Reason**: The primary CSV is consumed by the challenge evaluator; the auxiliary CSV gives the medical reviewer review flags and reasons.

### 15. `README.md` (Modify)

*   **Type / Scope**: User and evaluation documentation.
*   **Proposed Changes**: Document prerequisites, local Ollama setup, the exact LangChain/Ollama model, CLI commands, input/output paths, privacy handling, index metadata, cosine metric and 0.90 threshold, evaluation metrics, fallback behavior, three errors, limitations, and estimated cost when applicable.
*   **Reason**: The deliverable requires implementation decisions and measurable results to be reproducible.

### Verification Plan

*   **Compilation/Build**: Run the existing virtual environment at Python 3.14.7 and verify the project can import and start the CLI.
*   **Unit Tests**: Run `uv run pytest` or the repository-standard test command after all test modules are created.
*   **Privacy Tests**: Verify no RUT, phone, email, or person text reaches mocked Ollama or persisted SQLite records. Run the full 10-referral PII matrix, including boundaries and overlapping matches, and verify fail-closed behavior on redaction failure.
*   **KNN Tests**: Verify cosine ordering, 0.90 boundary behavior, 3-of-5 voting, tie handling, and human-review fallback.
*   **Evaluation**: Run leave-one-out classification on the 40 labeled referrals and report confusion matrices, per-class metrics, human-review rate, and zero labeled Urgent-to-Regular outcomes.
*   **Fallback Test**: Stop or mock Ollama and verify that the exact keyword mapping and precedence run, negated signals do not activate alarms, `Otra` is used only for the defined stable cases, and multiple or unresolved matches go to human review. Verify fallback use is marked in the SQLite diagnostic table.
*   **Rule Test**: Load the canonical rule set and verify U-01 through R-02 produce the documented urgency and review outcomes, including Preferente/KNN contradictions and guide Urgent/KNN conflicts.
*   **Integration Test**: Run `init`, `batch`, `query`, and `evaluate`, stop and restart the process, and verify the index is reused rather than rebuilt when unchanged.
*   **Output Validation**: Verify exactly 120 rows, exact allowed labels, explanation length of 30 words or fewer, confidence in the documented 0.0 to 1.0 range or documented low/medium/high representation, and no PII.
