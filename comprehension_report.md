# Stage 6 - Comprehension Test

## What the feature is

The feature is a local Python CLI prototype that proposes specialty and urgency for 120 medical-referral texts. It uses only the 40 labeled referrals for five-neighbor KNN, applies a local urgency guide, redacts PII, maintains a persistent SQLite index, and routes uncertain cases to human review. Final medical decisions remain human.

## What the feature is not

It is not a clinically validated classifier, a supervised training system, a remote-AI service, or a guarantee that urgent cases will never be missed. It does not index the 80 unlabeled referrals or make final clinical decisions.

## Stage 5 remediation verification

### 1. Ollama fallback rule: Resolved

The design now defines specialty keyword groups with priority, exact fallback precedence, Urgent/Preferente/Regular outcomes, and the boundary between `Otra` and human review. It also records fallback status and matched rule IDs in the SQLite diagnostic table.

Affected sections:

* `CUJ 4: Ollama is unavailable`
* `src/infrastructure/ollama.py`

### 2. Negation and guide/KNN contradiction handling: Resolved

The design now defines negation markers, an eight-word or linked-clause scope, hypothetical-phrase handling, and exact guide/KNN outcomes. It distinguishes Preferente plus review from direct Revisión humana and prevents Urgent from becoming Regular.

Affected sections:

* `Technical Plan (Architecture)`, urgency module
* `tests/test_evaluation.py`

### 3. Fail-closed PII matrix across all 10 PII-bearing referrals: Resolved

The design requires testing every supplied PII-bearing referral against original values and known variants across Ollama, SQLite, logs, explanations, and CSV output. It also defines fail-closed behavior for model or validation failure.

The identified PII-bearing referrals are DER-014, DER-015, DER-018, DER-036, DER-042, DER-096, DER-100, DER-103, DER-114, and DER-119.

Affected sections:

* `Technical Plan (Architecture)`, redaction and privacy-test paragraphs
* `src/core/preprocessing.py`
* `tests/test_anonymize.py`

### 4. 0.90 threshold framing: Resolved

The design consistently describes 0.90 as a preliminary configurable cosine-similarity boundary, not probability or clinical confidence. It requires leave-one-out distributions and measured outcomes.

### 5. Decoupled urgency/specialty decisions: Resolved

KNN is limited to specialty. The urgency guide exclusively controls priority. The design prevents guide-detected or labeled Urgent cases from becoming Regular.

### 6. Canonical urgency-guide and diagnostic schemas: Resolved

The privacy-safe diagnostic schema is defined at a field level. It includes referral ID, specialty suggestion, cosine score, neighbors, vote counts, rule IDs, negation matches, fallback status, review reason, and final proposal.

The design now lists concrete U-01 through R-02 rule instances derived from `06_derivaciones/guia_urgencia.md`, including positive signals, negation scope, urgency values, and review requirements.

### 7. Simplified one-store SQLite indexing: Resolved

The design uses one versioned SQLite store, one staged/transactional replacement, one diagnostic table area, and no raw text or PII duplication.

## Remaining ambiguities

None for the three Stage 5 items covered here.
