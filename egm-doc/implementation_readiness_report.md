# Stage 9 - Implementation Readiness Test

## Scope

Read-only spec-to-code readiness review of `context/design.md` against the current Python project layout and supplied datasets.

## Blockers

### CLI contract

The design names `init`, `update`, `query`, `batch`, and `evaluate`, but does not fix subcommand syntax, default database path, input/output flags, protected text source, output location, or exit codes. An implementation must choose these details.

### SQLite contract

The design names metadata and diagnostic fields but not table names, columns, types, keys, indexes, schema-version format, database path, or diagnostic write semantics. The 40 vectors and one-store diagnostic records need a concrete database schema.

### Urgency-label contradiction

The canonical guide table uses `Urgente`, while the contradiction table and exact outcomes contain inconsistent English `Urgent` wording and one sentence says a guide-urgent/KNN contradiction becomes `Preferente`. The final output, KNN contradiction behavior, and review wording must use one label set.

### Confidence contract

The design leaves `confianza` as numeric or categorical and does not define the final representation or validation rule. This affects `salida.csv` validation and tests.

## Major findings

### Dependency contract

The project dependencies do not yet specify the exact LangChain/Ollama package and version, `sqlite-vec` package and version, CLI framework, test runner, or resolved Python runtime.

### PII overlap and fail-close behavior

The existing anonymizer replaces ranges but does not merge overlaps. It does not expose a review outcome when spaCy fails. The test specification does not yet exist in full.

### Rule parsing

The canonical rule table uses word-window and linked-clause negation concepts but does not specify tokenizer, clause parser, or overlap precedence. This still requires implementation decisions.

### Test files

`tests/test_evaluation.py` is absent. `tests/test_anonymize.py` is present but still has basic coverage rather than the full PII matrix.

## Resolved areas

* The module split separates preprocessing, embeddings, index, classifier, loaders, urgency rules, CLI, and evaluation.
* The design keeps LangChain limited to Ollama embeddings.
* The design keeps KNN limited to specialty and uses guide rules for urgency.
* The design retains the five-column `salida.csv` contract.
* The design calls for one versioned SQLite store rather than separate vector and sidecar systems.

## Readiness conclusion

The design is not ready for code implementation until the CLI contract, SQLite schema, confidence format, exact urgency labels, rule parser behavior, dependencies, and test files are made explicit.
