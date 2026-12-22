# Phase 9.9.1 — Evaluation architecture

Evaluate retained local continuity proposals against independently annotated directed track pairs within a single fixed-camera video/session. Reference labels are positive, negative or uncertain. Unlabelled proposals are counted separately, never treated as negatives. Explicit negative pairs absent from the retained queue count as true negatives. Positive pairs absent from the queue count as false negatives, including pairs omitted by capacity limits. The reference must cover the intended evaluation slice; the caller is responsible for its provenance and completeness. An empty batch has no embedded scope, so its association with the reference must be verified by the caller. This is not an identity recognition benchmark. No database writes, appearance comparisons or automatic linking occur. Metrics, reference file loading and ranking evaluation are deferred.


## Phase 9.9.3 — Evaluation Metrics

Phase 9.9.3 adds descriptive metrics for retained local continuity proposals: precision, recall, F1, specificity, accuracy, negative predictive value and definite-label prediction coverage. Undefined ratios return None (JSON null); uncertain and unlabelled predictions are excluded from confusion-based metrics. Accuracy and specificity apply only to explicitly labelled pairs. Recall measures the retained queue, not uncapped generation. F1 uses 2TP/(2TP+FP+FN). No identity linking, dependency or database changes. Ranking, threshold analysis and real-data validation remain future work. 39 dedicated tests and 167 related tests passed locally; full regression pending. Expected Windows total: 1861.


## Phase 9.9.4: Candidate ranking

See [REID_RANKING_EVALUATION.md](REID_RANKING_EVALUATION.md) for the versioned retained-queue ranking protocol, Top-K cutoffs, judged precision, recall, uncertainty bounds, coverage, empty scope requirements and limitations. Unknown labels occupy their original ranks. This is a separate read-only evaluation API; existing confusion counts and metric definitions are unchanged.


## Phase 9.9.5: Threshold and policy evaluation

See [REID_POLICY_EVALUATION.md](REID_POLICY_EVALUATION.md) for bounded development/validation-only policy comparisons on fixed reference and span sets, pooled/macro metrics, per-video ranking, conservative precision bounds, budget controls, provenance fingerprints and optional explicit selection criteria. The evaluator never applies or approves a policy. Existing metrics and ranking definitions are unchanged.


## Phase 9.9.6: Error analysis and failure cases

See [REID_ERROR_ANALYSIS.md](REID_ERROR_ANALYSIS.md) for directed-pair outcome diagnostics, original-queue replay validation, missed-positive gate/cap and absent-span reasons, alternative-proposal counts, bounded immutable reports and provenance fingerprints. Unknown labels are not negatives; operational reasons do not establish causal tracking or identity failures. Existing metrics and ranking definitions are unchanged.


## Phase 9.9.7: Evaluation reporting and export

See [REID_EVALUATION_REPORTING.md](REID_EVALUATION_REPORTING.md) for versioned single-case reports and standalone multi-video policy exports, JSON/CSV schemas, optional pair diagnostics, no-overwrite export, byte budgets, manifest verification, explicit source-span schema and CLI. The report is read-only, does not calibrate on test data, and does not change existing metric definitions.


## Phase 9.9.8: Evaluation service and integration

See [REID_EVALUATION_SERVICE.md](REID_EVALUATION_SERVICE.md) for direct
evaluation of persisted review batches against independent references.
The service materializes the complete original source slice and requires
exact queue replay. Reports add database-local source provenance while
preserving standalone export compatibility. Reviewer decisions are not
ground truth. The service performs no database writes or identity matching.


## Phase 9.9.9: Phase acceptance

See [REID_PHASE_ACCEPTANCE.md](REID_PHASE_ACCEPTANCE.md) for engineering
acceptance across native OSNet export, appearance extraction, gallery,
matching, independent continuity review/persistence, evaluation and export.
The JUnit evidence audit separates required software checks, genuine
checkpoint verification and research validation. Phase acceptance does not
claim real-data Re-ID accuracy, automatic identity linking or appearance/
geometry fusion.
