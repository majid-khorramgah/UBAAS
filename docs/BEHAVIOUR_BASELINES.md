# Behaviour recognition baselines

Phase 14.3 implements independent binary classifiers per duration-capable category: Random Forest, Logistic Regression and probabilistic SVM. Features summarize normalized image-plane box area, aspect ratio, motion, jointly observed coverage, inter-track distances and optional pose confidence. Missing feature families have explicit presence indicators. No physical speed or social interaction is inferred from proximity alone. Pose confidence is not a pose geometry descriptor. Window-level scores are not localized event boundaries or calibrated scientific probabilities.

ReviewedExample requires explicit positive/negative labels and a review reference, approval assertion and split group. Unknown categories are omitted, not negatives. This is a caller-provided contract, not database verification. Supply independently reviewed negatives and group identifiers that keep related subjects/sites together. Evaluation rejects shared video IDs, hashes and groups; it cannot detect incorrectly assigned groups or visually duplicated videos. Dataset construction and database verification are future phases. No automatic annotation writes or approvals.

Use train_baseline(spec, examples, algorithm, seed, parameters), recognize(model, window), evaluate_baseline(model, held_out_examples). The demo uses synthetic labels only. Model persistence uses pickle: never load untrusted files; checksum verifies integrity, not trust. Use the same Python/scikit-learn environment for loading. Files are created exclusively, not overwritten. Split metadata is retained, not source images. Model registry integration uses the existing recognizer interface.

Run `python -m scripts.demo_behaviour_baselines` and `python -m pytest tests/test_behaviour_baselines.py -q`. Install the single requirements.txt. No migration. Scientific validation not assessed.


## Phase 14.3 stability patch

Explicit group-disjoint SVM probability calibration replaces deprecated probability=True. Insufficient independent calibration groups are rejected; retrain old SVM artifacts. Windows native Qt COM and geometry diagnostics remain open; offscreen is diagnostic only. See docs/verification/PHASE_14_3_STABILITY.md.
