# Medical Referral CLI Prototype

* **Author:** cardenware
* **Date:** 2026-12-16

## Overview

Build a Python 3.14 terminal application that writes a primary `salida.csv` for the referral dataset and also accepts a point query for a new referral. The application will use LangChain to interact with a local Ollama service running `embeddinggemma-2:latest`, a persistent SQLite/`sqlite-vec` index, and the 40 labeled referrals as the only semantic references. KNN will propose specialty. A local urgency guide will control priority; uncertain, conflicting, or alarm cases will go to human review.

The first output is a CSV with one row per referral in the documented evaluation format. The implementation will also expose a terminal query. It remains a prototype for fictitious data and does not make the final medical decision.

The batch workflow also needs a reviewer-facing auxiliary output at `output/revision_revisores.csv`, beside `output/salida.csv`. It contains only referrals with `requiere_revision=true`, links to the primary CSV by `derivacion_id`, and includes a stable reason code with a clear Spanish explanation. It leaves the primary CSV's exact five-column evaluator contract unchanged. Urgent referrals requiring review appear first, with `urgencia=Urgente` and `requiere_revision=true` as independent fields.

## Analysis

The reviewers agree that KNN should support specialty classification, not urgency. The local guide must remain the source of truth for priority. A detected alarm should activate the matching guide urgency and human review. A contradiction, negated or ambiguous symptom, low similarity, lack of a five-neighbor vote majority, or tie should fail safely to human review.

The 90% value is a cosine-similarity threshold over embeddings in the 0.0 to 1.0 range. It is not a probability or a calibrated confidence value. The implementation should rank the five labeled neighbors by cosine similarity and expose the metric and nearest score in diagnostics. Ollama embeddings should be normalized consistently before similarity computation.

The 40 labeled referrals are a small basis. Evaluation must exclude the queried referral from its own neighborhood, use a reproducible method such as leave-one-out, and report a confusion matrix, per-class behavior, human-review rate, and any labeled Urgent case classified as Regular. No result should claim that the prototype is clinically safe beyond this data.

Personal data must be redacted before embedding, persistence, logging, explanation, or model output. The redaction step will use the existing spaCy `es_core_news_lg` model for person, organization, and location entities, plus regular expressions for RUT, phone, and email values. The detected ranges should be replaced by safe placeholders and should be checked once more before an embedding or output is accepted. LangChain should connect only to local Ollama endpoints, such as through `OllamaEmbeddings`, and should not send redacted or original text to a remote model provider. Ollama should run locally. If redaction or the embedding service fails, the application should use the documented local rule or route unresolved cases to human review. It must mark fallback use and must not send referral text to an external service.

For explanations, local Ollama runs the model configured in `OLLAMA_EXPLANATION_MODEL` (default `gemma4:12b`) only to select a short, exact excerpt from the already-redacted referral. The application validates that the excerpt occurs in the source, then composes and checks the final explanation against the 30-word limit. The LLM does not classify specialty or urgency and does not make review decisions. If generation or excerpt validation fails, use a clearly marked deterministic local extraction; if anonymization fails, do not quote the original text and route the case to human review.

The primary CSV preserves the evaluator's fixed five-column contract. Separate diagnostics retain KNN suggestions, activated urgency rules, fallback origin, review reasons, and final proposals. The reviewer-facing sidecar is generated from current batch results without changing that primary format.

SQLite metadata should include the embedding model, model revision or fingerprint, vector dimensions, index schema, source hash, and redaction configuration. The index should contain only the 40 labeled records. Reindexing should be atomic and should not run when source inputs and configuration are unchanged. Persisted and new embeddings must never mix model revisions.

The implementation should remain proportional to the dataset. The fixed 40-row index does not justify a distributed service or a complex framework. LangChain will serve as the Ollama integration boundary for embedding calls; it does not replace the redaction, SQLite, KNN, urgency-rule, or evaluation responsibilities. Small modules for redaction, LangChain/Ollama embedding, index operations, KNN classification, urgency rules, output normalization, and evaluation are sufficient.

### Batch review handoff

The handoff identifies a gap between information available to the program and information delivered to the medical reviewer. Batch processing already calculates review flags and reasons, and SQLite diagnostics retain them, but the primary CSV contains only the five evaluator fields. The point-query JSON exposes more detail, but it does not serve the batch workflow.

The smallest change is `output/revision_revisores.csv`, produced from the same in-memory results as `output/salida.csv`. It contains one row per referral where `requiere_revision=true`, keyed by `derivacion_id`. Reusing the batch results avoids treating the persistent diagnostics table as a current-run export: diagnostics are also written by point queries and are committed as rows, not as a batch snapshot. No new classifier, database table, or review service is needed for this handoff.

The artifact should keep the overall review flag, specialty/urgency/other review dimensions, and their reasons distinct. Each reason has a stable code and a clear Spanish explanation. Rows with `urgencia=Urgente` appear before other review rows. Their urgency value remains `Urgente` while `requiere_revision=true`; “Revisión humana” must not erase the urgency. Preserve input order among rows with the same urgency priority. The artifact must not contain referral text or other raw personal data.

Review reasons need to help a person understand what needs checking. Existing reason codes and urgency-rule identifiers can support stable machine-readable values, but opaque codes alone may not answer the medical reviewer's question. Use deterministic Spanish explanations mapped to stable codes and keep the reason dimension explicit. Give each dimension its own code/explanation pair so multiple reasons do not become an ambiguous combined cell. Do not generate free-text reasons from referral text.

Validate that each artifact ID exists in the current batch and occurs once; do not export historical SQLite rows. The batch command also accepts a custom primary `--output` path, so the auxiliary file should be placed beside the configured primary output while retaining the filename `revision_revisores.csv`; the default is `output/revision_revisores.csv`. Generate and validate both files before reporting success. If either output cannot be written, return a failure and ensure an older auxiliary report is not presented as the current batch. A multi-file transaction, run manifest, or feature flag may add complexity beyond this small local batch and is not required.

The lenses found no need to change the evaluator's CSV contract or urgency classifier. The main risks are that a second file can be mismatched or stale, reason codes may not be actionable, and urgent cases could be confused with ordinary review cases. Deriving the auxiliary file from the batch results, validating its IDs, pairing reason codes with Spanish explanations, and placing urgent review cases first address these risks without adding an interface or changing the clinical decision workflow. The reviewer only consults the artifact; the tool does not record or adjudicate the final decision. In the follow-up pass, six lenses completed; the Zoom Out reviewer could not start on its retry and is marked **not run** for that pass. The initial Zoom Out review did complete.

## Goals vs. Non-Goals

* **In-Scope Goals:**
  * Produce `salida.csv` with one row per referral.
  * Produce `output/revision_revisores.csv` from the same batch results as `output/salida.csv`, without changing the exact five-column primary schema.
  * Include only referrals where `requiere_revision=true`, with one row per referral joined by `derivacion_id`.
  * Show whether review is required, the relevant review dimension(s), and why.
  * Pair each stable reason code with a clear Spanish explanation.
  * List urgent referrals requiring review first while preserving `urgencia=Urgente` and `requiere_revision=true` as independent fields; preserve source order within each priority group.
  * Validate that review-artifact IDs correspond to the current batch and do not duplicate IDs.
  * Keep referral text and raw personal data out of the review artifact.
  * Support a terminal query for new referral text.
  * Redact names, RUT, phone numbers, and email addresses before processing.
  * Use spaCy for named entities and regular expressions for RUT, phone, and email values.
  * Generate embeddings through LangChain using local Ollama and `embeddinggemma-2:latest`.
  * Use the local Ollama model configured in `OLLAMA_EXPLANATION_MODEL` (default `gemma4:12b`) to select literal evidence for explanations, with code enforcing source grounding and the 30-word limit.
  * Persist and reuse a SQLite/`sqlite-vec` index built from the 40 labeled referrals.
  * Suggest one of the six allowed specialties through five-neighbor KNN.
  * Apply the local urgency guide before KNN, with human review for uncertainty or contradiction.
  * Compare the component against the local simple rule on the 40 labeled referrals.
  * Report metrics, privacy checks, fallback behavior, and three clear errors.
* **Out-of-Scope Non-Goals:**
  * Training a supervised model.
  * Indexing the 80 unlabeled referrals as semantic references.
  * Sending identifiable text to external services.
  * Making the final clinical decision.
  * Training or operating on real patient data.
  * Building a web or graphical interface.
  * Claiming clinical validity beyond the supplied fictitious dataset.
  * Changing the evaluator's five-column CSV contract or adding a new classifier.
  * Recording or adjudicating the clinician's final decision in this feature; that workflow remains outside scope until explicitly requested.

## Alternatives Weighed

* **KNN alone for specialty and urgency:** Rejected because semantic similarity does not establish urgent clinical priority.
* **Using all 120 referrals in the vector index:** Rejected because the 80 unlabeled rows can add unsupported neighborhood labels and would violate the selected scope.
* **Rebuilding the index on every run:** Rejected because it adds cost and can mix model revisions or leave partial state.
* **Adding a remote generative AI service:** Rejected because it may expose personal data and is unnecessary for the required local prototype.
* **Adding a separate Ollama HTTP client instead of LangChain:** Rejected for this scope because LangChain provides the integration boundary and keeps Ollama embedding use consistent with the CLI.
* **Using LangChain for urgency or medical decisions:** Rejected because KNN and the local guide must remain deterministic and under the application's direct control.
* **Using Gemma to make clinical decisions or write unverified free-form explanations:** Rejected because the model must not change specialty or urgency, and explanations must be traceable to the redacted source.
* **Exposing PII in command-line arguments or logs:** Rejected because it contradicts privacy requirements.
* **Using 90% as a calibrated confidence score:** Rejected because the supplied value is a preliminary similarity threshold, not a probability.
* **Adding internal decision fields to `salida.csv`:** Rejected because the evaluator contract is fixed at five columns; diagnostic and review details remain separate.
* **Using SQLite diagnostics as the only batch handoff:** Not selected because the reviewer needs a batch-facing artifact, and the persistent table also receives point-query diagnostics without a current-batch boundary.
* **Returning review details only from the point-query JSON:** Not selected because the identified gap concerns the batch output used by the medical reviewer.
* **A distributed or production-scale vector service:** Rejected because 40 reference rows make a local SQLite index sufficient for the prototype.

## Key Decisions & Staging for Next Steps

* The primary deliverable is a batch `salida.csv`; the point-text query is a secondary CLI mode.
* LangChain will be the Ollama client integration, using `OllamaEmbeddings` with `embeddinggemma-2:latest` and a local endpoint.
* LangChain `ChatOllama` will use the locally configured `OLLAMA_EXPLANATION_MODEL` (default `gemma4:12b`) only to select an exact excerpt from anonymized text; application code composes the explanation, validates the quote, and enforces the 30-word maximum.
* If Gemma is unavailable or returns unsupported evidence, a marked deterministic local extraction preserves the output path; a redaction failure never exposes or quotes source text.
* The index uses exactly the 40 labeled referrals.
* KNN uses five neighbors, but applies to specialty only.
* Specialty requires at least three matching votes among five and rejects ties or weaker majorities.
* The nearest-neighbor 90% threshold is preliminary and configurable. Cosine similarity must be in the 0.0 to 1.0 range for normalized embeddings.
* Retrieve the five nearest labeled referrals ranked by cosine similarity.
* Trigger human review when the highest similarity is below 0.90, when specialty has no clear majority of at least three of five, or when an urgency rule requires review.
* Urgency uses the local guide first and can never be downgraded to Regular after a detected alarm or contradiction.
* Symptom negations do not activate alarm rules.
* KNN, active urgency rules, fallback status, and final decision are recorded separately.
* Evaluation excludes the query from the neighborhood and verifies that no labeled Urgent referral becomes Regular.
* The CLI must support safe initialization, update, batch query, point query, and evaluation behavior with stable input paths and output locations.
* The primary `salida.csv` remains exactly five columns for evaluator compatibility.
* The auxiliary output is `output/revision_revisores.csv`, contains only review-required referrals, and is generated from the same batch results as the primary CSV rather than SQLite history.
* Each sidecar record has one `derivacion_id`, distinct review dimensions, stable reason code(s), and clear Spanish explanation(s); it includes no referral text or raw personal data.
* Urgent review cases appear first; `urgencia=Urgente` and `requiere_revision=true` remain separate fields. Preserve source order within urgency groups.
* If `batch --output` changes the primary CSV path, place `revision_revisores.csv` alongside that output.
* The batch reports success only if both outputs are written and validated; a failed write returns an error and must not leave an older sidecar looking current.
* The reviewer consults the report; the tool neither records nor adjudicates the final decision.
* The auxiliary CSV has fixed reason-code and Spanish-explanation columns for specialty, urgency, and other review, plus `reglas_urgencia`; mappings use existing reason values and rule IDs.
