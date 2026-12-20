# Changelog

Engineering milestone history for UBAAS. Entries describe implementation and
verification status; they do not imply a public release or scientific validation.

## Unreleased

### Phase 6.2.2 — YOLO Detector Implementation (2026-12-20)

- Add a lazy, optional Ultralytics-backed YOLO detector conforming to
  `DetectorInterface` and compatible with `DetectionService`.
- Preserve original frame metadata, validate box geometry and class outputs,
  support empty results and controlled model lifecycle.
- Add optional YOLO requirements and 29 mock-backed adapter tests.
- Document usage, provenance requirements, limitations, and acceptance gates.
- Combined detection/configuration/adapter test subset: 169 passed in the
  review workspace. Windows full-suite and real-model checks remain pending.
- No database schema, existing annotation models, or original media changed.

### Phase 6.2.1 — YOLO Model Configuration

- Baseline snapshot contains validated immutable YOLO options.
- User-reported complete test suite: 221 passed in 49.26 seconds.
