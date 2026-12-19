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
* **CLI fallback output:** The primary CSV contract needs a compatible record of fallback use and review reasons without changing its required five columns.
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
*   **Then**: The component applies the local fallback rule, marks fallback use in diagnostics, and sends unresolved urgency or privacy cases to human review.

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

The redaction module receives raw text and returns redacted text with placeholders. It checks the result for known PII patterns before any LangChain, SQLite, explanation, log, or CSV operation.

The embedding module wraps LangChain and `OllamaEmbeddings`. It sends only redacted text to the local Ollama endpoint configured for `embeddinggemma-2:latest`, validates the returned vector dimension, normalizes the vector for cosine similarity, and records model metadata with the embedding.

The index module stores the 40 labeled vectors and their IDs, specialty, urgency, alarm status, model identity, vector dimension, redaction configuration, source hash, and schema version in SQLite. It performs cosine-nearest-neighbor searches through `sqlite-vec` or, if the extension cannot expose a cosine operation for the environment, retrieves the five nearest vectors using the implemented normalized-vector metric while keeping cosine scoring at the application boundary. It should not persist raw referral text.

The classification module ranks five labeled neighbors by cosine similarity. It assigns specialty only when at least three of five neighbors agree and when the top neighbor meets or exceeds 0.90. Otherwise it marks the specialty proposal for human review.

The urgency module applies the guide independently from KNN. An active alarm or a guide/KNN contradiction returns the guide's priority and human review. A negated symptom does not activate an alarm. A missing or ambiguous match also returns human review. KNN urgency votes are not used for the final priority.

The decision module combines the outputs without allowing a labeled or detected urgent case to become `Regular`. It keeps four separate records: the KNN specialty suggestion, the activated urgency rules, the fallback status, and the final proposed decision. The primary CSV remains in the documented five-column format. Internal trace data is written to a separate diagnostic sidecar or SQLite run table when needed.

The CLI provides batch, point-query, index, update, and evaluation operations. Repeated updates read source hashes and metadata before work; unchanged inputs return no-op. Reindexing builds in a staged database or temporary index and replaces the previous index only after validation. Ollama failures return the documented local fallback and mark fallback use; unresolved cases go to human review.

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
*   **Reason for Rejection**: Rejected provisionally by author: keep the required CSV unchanged and use a separate diagnostic sidecar or database fields for traceability.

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
    *   `src/utils/anonymizer.py` contiene la API pública de anonimización.
    *   `src/utils/folders.py` contiene operaciones centralizadas de archivos y directorios.
    *   `src/anonymizer.py` fue eliminado tras migrar las importaciones al nuevo módulo.

### 5. `src/core/classifier.py` (Create)

*   **Type / Scope**: Domain classification.
*   **Proposed Changes**: Retrieve five labeled vectors, normalize vectors if required, calculate cosine similarity, rank neighbors from highest to lowest, count specialty votes, and require the highest score at least 0.90 plus at least three matching neighbors. Return separate fields for specialty suggestion, top score, neighbor IDs, active review reason, and final specialty or `Revisión humana`.
*   **Reason**: Keeps similarity and specialty voting independent from Ollama and urgency logic.

### 6. `src/infrastructure/loaders.py` (Create)

*   **Type / Scope**: CSV and guide loading.
*   **Proposed Changes**: Load referral and label CSVs with explicit schemas, validate IDs, labels, missing fields, and duplicate IDs, and join the 40 labels to their referral texts. Load or compile the urgency-guide rules from `06_derivaciones/guia_urgencia.md` or a versioned rule data structure derived from it.
*   **Reason**: Centralizes source-of-truth parsing and prevents silent malformed-input behavior.

### 7. `src/infrastructure/ollama.py` (Create)

*   **Type / Scope**: LangChain/Ollama integration.
*   **Proposed Changes**: Configure a local-only Ollama endpoint with `OllamaEmbeddings(model="embeddinggemma-2:latest")`, redact input before calling, validate the returned dimension, normalize vectors for cosine similarity, and translate connection, timeout, missing-model, and malformed-result failures into safe application errors. No remote endpoint or API key is accepted.
*   **Reason**: Isolates LangChain/Ollama dependencies from classification and persistence.

### 8. `src/infrastructure/sqlite_vec.py` (Create)

*   **Type / Scope**: Persistent vector index.
*   **Proposed Changes**: Open or create SQLite, load `sqlite-vec`, store model identity, model fingerprint, vector dimension, schema version, source hash, redaction configuration, referral ID, specialty, urgency, and alarm status. Store no raw referral text. Detect incompatible metadata, build replacements in a staged database or temporary index, validate row counts and dimensions, then atomically switch to the new index and retain rollback metadata.
*   **Reason**: Provides reuse, compatibility checks, and safe reindexing.

### 9. `tests/test_anonymize.py` (Modify)

*   **Type / Scope**: Privacy unit tests.
*   **Proposed Changes**: Preserve existing RUT, email, phone, and person tests. Add overlapping replacements, organization/location entities, negated symptoms, ambiguous text, model-load failure, and post-redaction PII checks. Verify original values do not reach a mocked embedding boundary or log sink.
*   **Reason**: Privacy acceptance depends on input, output, and integration boundaries.

### 10. `tests/test_classifier.py` (Create)

*   **Type / Scope**: KNN unit tests.
*   **Proposed Changes**: Test cosine ranking, 0.90 threshold boundaries, five-neighbor retrieval, three-of-five specialty voting, ties, fewer-than-five neighbors, normalized-vector behavior, and no Urgent-to-Regular downgrade.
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
*   **Proposed Changes**: Implement leave-one-out classification over the 40 labeled referrals; verify the no-Urgent-to-Regular rule, confusion matrices, per-class metrics, review rate, fallback count, and three explained errors.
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
*   **Privacy Tests**: Verify no RUT, phone, email, or person text reaches mocked Ollama or persisted SQLite records.
*   **KNN Tests**: Verify cosine ordering, 0.90 boundary behavior, 3-of-5 voting, tie handling, and human-review fallback.
*   **Evaluation**: Run leave-one-out classification on the 40 labeled referrals and report confusion matrices, per-class metrics, human-review rate, and zero labeled Urgent-to-Regular outcomes.
*   **Fallback Test**: Stop or mock Ollama and verify that the local rule runs, fallback use is marked, and unresolved cases are sent to human review.
*   **Integration Test**: Run `init`, `batch`, `query`, and `evaluate`, stop and restart the process, and verify the index is reused rather than rebuilt when unchanged.
*   **Output Validation**: Verify exactly 120 rows, exact allowed labels, explanation length of 30 words or fewer, confidence in the documented 0.0 to 1.0 range or documented low/medium/high representation, and no PII.
