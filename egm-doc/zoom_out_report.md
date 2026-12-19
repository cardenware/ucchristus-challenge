# Stage 5 - Initial Zoom Out Review

## Scope

Full review of `context/design.md` against `egm-doc/concepts_brief.md`, project requirements, urgency rules, privacy requirements, and the existing source layout.

## Findings

### Blocker - Ollama fallback behavior is not implementable

The design says an unavailable embedding service will apply a local fallback, but it does not define the keyword rule or how the rule proposes specialty and urgency. Acceptance CA4 and R6 require a marked fallback result. The design must identify the simple-rule behavior from the challenge data and define the fallback as a deterministic, privacy-safe decision.

### Major - Negation and contradiction rules are too abstract

The guide says negated symptoms do not activate alarms, but the design gives no negative-scope algorithm or exact rule representation. It must distinguish phrases such as "sin dolor de pecho" from positive phrases before applying alarm terms. It must also define how guide evidence and KNN specialty evidence can contradict one another without converting a guide-urgent case to Regular.

### Major - Redaction does not prove complete PII removal

SpaCy and regex can miss person names and identifiers outside their patterns. A second scan of a short placeholder list is not a privacy guarantee. The design needs explicit PII test coverage for all 10 supplied PII-bearing referrals, a fail-closed rule when detection fails, and validation against the original known PII values in tests.

### Major - The 0.90 cosine threshold lacks calibration evidence

The threshold is preliminary and the small labeled set has only 40 records and 8 Urgent cases. The design should report measured cosine distributions or leave-one-out results before using 0.90 as a fixed gate. It should describe the threshold as a configurable prototype boundary, not clinical confidence.

### Major - The urgency guide needs one canonical machine-readable representation

Loading prose from the Markdown guide or maintaining a separate derived structure can cause rule drift. The design needs versioned, testable machine-readable rules derived once from the guide, with no duplicate interpretation path.

### Major - Urgency and specialty uncertainty are combined too broadly

Low specialty similarity and urgency ambiguity can produce one general review result. The design should keep specialty and urgency as separate decisions, then combine final output: the guide exclusively determines priority and KNN affects specialty only.

### Major - Diagnostics and privacy require a clearer split

A sidecar or SQLite run table is not yet settled. The design can keep one privacy-safe diagnostic schema, while an optional protected original-text view is not needed for this prototype. Explanations should cite redacted clinical facts and stable rule IDs rather than broad context or PII.

### Major - Review queue load can grow unpredictably

Applying review for every low-confidence specialty or ambiguous condition can overwhelm the process without workload limits. The design should separate routine proposals from urgent safety cases and require a traceable review reason for each row.

### Nit - The 40-row index is still more complex than necessary

Atomic reindexing, model namespaces, source hashes, schema versions, and a sidecar may be useful, but one versioned SQLite database with staged replacement is simpler than multiple independent audit stores.

## Cross-Stage Synthesis

1. Define a deterministic fallback rule before implementation.
2. Make negation and guide-rule matching explicit and testable.
3. Make PII removal fail closed and verify all 10 supplied PII-bearing inputs.
4. Separate specialty and urgency decisions.
5. Calibrate or report the 0.90 threshold without claiming clinical confidence.
6. Choose one canonical guide representation and one privacy-safe diagnostic schema.
