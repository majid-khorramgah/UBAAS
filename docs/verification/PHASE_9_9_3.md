

## Phase 9.9.3 — Evaluation Metrics

Phase 9.9.3 adds descriptive metrics for retained local continuity proposals: precision, recall, F1, specificity, accuracy, negative predictive value and definite-label prediction coverage. Undefined ratios return None (JSON null); uncertain and unlabelled predictions are excluded from confusion-based metrics. Accuracy and specificity apply only to explicitly labelled pairs. Recall measures the retained queue, not uncapped generation. F1 uses 2TP/(2TP+FP+FN). No identity linking, dependency or database changes. Ranking, threshold analysis and real-data validation remain future work. 39 dedicated tests and 167 related tests passed locally; full regression pending. Expected Windows total: 1861.
