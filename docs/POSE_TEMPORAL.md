# Phase 14.4 — YOLO-Pose and temporal model integration

The adapter implements the Phase 14.2 PoseExtractor protocol. Supply a trusted local pose checkpoint and independently verified SHA256. No automatic download. RGB crops are converted to BGR for Ultralytics. Multiple detected people are ambiguous and produce no pose. COCO17 normalized crop coordinates and confidence are retained; invalid joints are missing.

The experimental GRU uses 17 × (x,y,confidence,presence) plus elapsed and delta seconds. Missing observations retain explicit masks. It supports individual duration labels only; independent sigmoid scores are proposals, not validated events. Window-level predictions do not establish continuous behaviour or exact boundaries. Group behaviours and event segmentation are deferred. Training uses reviewed examples, explicit negatives, masked unknowns, disjoint video hashes/IDs and researcher-provided split groups. The caller must ensure group identifiers encode subject overlap. Validation loss is not scientific validation. Model is in memory only; checkpoint persistence and full provenance are deferred. No database changes. CPU default, CUDA optional and untested here. Model weights and pose checkpoint not bundled. Existing native Windows COM issue remains open.


## Phase 14.4.2 — Temporal checkpoint and local pose smoke test

Tensor-only GRU checkpoint save/load with SHA-256, explicit model specification and review references. Existing files are not overwritten. Optional local YOLO-Pose smoke test uses UBAAS_POSE_WEIGHTS and a blank RGB crop; it does not validate pedestrian pose accuracy. CUDA, real pedestrian inference and scientific validation remain pending. Native Windows Qt diagnostic remains open.
