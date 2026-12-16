# Medical Referral CLI Prototype

* **Author:** cardenware
* **Date:** 2026-12-16

## Overview

Build a Python 3.14 terminal application that writes a primary `salida.csv` for the referral dataset and also accepts a point query for a new referral. The application will use LangChain to interact with a local Ollama service running `embeddinggemma-2:latest`, a persistent SQLite/`sqlite-vec` index, and the 40 labeled referrals as the only semantic references. KNN will propose specialty. A local urgency guide will control priority; uncertain, conflicting, or alarm cases will go to human review.

The first output is a CSV with one row per referral in the documented evaluation format. The implementation will also expose a terminal query. It remains a prototype for fictitious data and does not make the final medical decision.

## Analysis

The reviewers agree that KNN should support specialty classification, not urgency. The local guide must remain the source of truth for priority. A detected alarm should activate the matching guide urgency and human review. A contradiction, negated or ambiguous symptom, low similarity, lack of a five-neighbor vote majority, or tie should fail safely to human review.

The 90% value is a cosine-similarity threshold over embeddings in the 0.0 to 1.0 range. It is not a probability or a calibrated confidence value. The implementation should rank the five labeled neighbors by cosine similarity and expose the metric and nearest score in diagnostics. Ollama embeddings should be normalized consistently before similarity computation.

The 40 labeled referrals are a small basis. Evaluation must exclude the queried referral from its own neighborhood, use a reproducible method such as leave-one-out, and report a confusion matrix, per-class behavior, human-review rate, and any labeled Urgent case classified as Regular. No result should claim that the prototype is clinically safe beyond this data.

Personal data must be redacted before embedding, persistence, logging, explanation, or model output. The redaction step will use the existing spaCy `es_core_news_lg` model for person, organization, and location entities, plus regular expressions for RUT, phone, and email values. The detected ranges should be replaced by safe placeholders and should be checked once more before an embedding or output is accepted. LangChain should connect only to local Ollama endpoints, such as through `OllamaEmbeddings`, and should not send redacted or original text to a remote model provider. Ollama should run locally. If redaction or the embedding service fails, the application should use the documented local rule or route unresolved cases to human review. It must mark fallback use and must not send referral text to an external service.

The CSV should preserve the evaluator's existing five-column contract. Separate diagnostic fields can preserve KNN suggestions, activated urgency rules, fallback origin, review reasons, and final decisions without breaking the primary format. A sidecar or other auditable diagnostic store is preferable to changing `salida.csv` before the evaluator contract is confirmed.

SQLite metadata should include the embedding model, model revision or fingerprint, vector dimensions, index schema, source hash, and redaction configuration. The index should contain only the 40 labeled records. Reindexing should be atomic and should not run when source inputs and configuration are unchanged. Persisted and new embeddings must never mix model revisions.

The implementation should remain proportional to the dataset. The fixed 40-row index does not justify a distributed service or a complex framework. LangChain will serve as the Ollama integration boundary for embedding calls; it does not replace the redaction, SQLite, KNN, urgency-rule, or evaluation responsibilities. Small modules for redaction, LangChain/Ollama embedding, index operations, KNN classification, urgency rules, output normalization, and evaluation are sufficient.

## Goals vs. Non-Goals

* **In-Scope Goals:**
  * Produce `salida.csv` with one row per referral.
  * Support a terminal query for new referral text.
  * Redact names, RUT, phone numbers, and email addresses before processing.
  * Use spaCy for named entities and regular expressions for RUT, phone, and email values.
  * Generate embeddings through LangChain using local Ollama and `embeddinggemma-2:latest`.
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

## Alternatives Weighed

* **KNN alone for specialty and urgency:** Rejected because semantic similarity does not establish urgent clinical priority.
* **Using all 120 referrals in the vector index:** Rejected because the 80 unlabeled rows can add unsupported neighborhood labels and would violate the selected scope.
* **Rebuilding the index on every run:** Rejected because it adds cost and can mix model revisions or leave partial state.
* **Adding a remote generative AI service:** Rejected because it may expose personal data and is unnecessary for the required local prototype.
* **Adding a separate Ollama HTTP client instead of LangChain:** Rejected for this scope because LangChain provides the integration boundary and keeps Ollama embedding use consistent with the CLI.
* **Using LangChain for urgency or medical decisions:** Rejected because KNN and the local guide must remain deterministic and under the application's direct control.
* **Exposing PII in command-line arguments or logs:** Rejected because it contradicts privacy requirements.
* **Using 90% as a calibrated confidence score:** Rejected because the supplied value is a preliminary similarity threshold, not a probability.
* **Changing `salida.csv` to include internal decisions:** Rejected provisionally because the evaluator format must remain compatible; internal traceability should use a separate store or optional sidecar until confirmed.
* **A distributed or production-scale vector service:** Rejected because 40 reference rows make a local SQLite index sufficient for the prototype.

## Key Decisions & Staging for Next Steps

* The primary deliverable is a batch `salida.csv`; the point-text query is a secondary CLI mode.
* LangChain will be the Ollama client integration, using `OllamaEmbeddings` with `embeddinggemma-2:latest` and a local endpoint.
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
