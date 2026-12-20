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

### Phase 6.2.3 — YOLO Integration Testing (2026-12-20)

- Added diagnostic image and bounded sequential-video smoke runner using the existing adapter and playback engine.
- Added new JSON report and optional annotated image without replacing existing files.
- Added 11 deterministic and 2 opt-in real-checkpoint integration tests.
- Verified real YOLO11n CPU runs on the public upstream image and generated repeated-frame video.
- Relevant combined subset: 239 passed with real weights enabled.
- Documented environment, model hash, real verification reports and VFR limitation.
- Full Windows/PostgreSQL and GPU validation remain pending.

### Phase 6.3.1 — Detection Database Architecture (2026-12-20)

- Added three ORM tables for independent detector runs, processed frames and raw observations.
- Added additive migration `30b6c3d00101` preserving the existing core schema.
- Added 42 PostgreSQL schema tests and verified upgrade/downgrade/re-upgrade against a disposable PostgreSQL 16.2 database.
- Full suite with real YOLO checkpoint/sample opt-in: 305 passed in 4.97 s in the Linux review workspace.
- Consolidated dependencies in `requirements.txt` and corrected stale installation references. No new project runtime package.
- Detection write repository and cross-table coordinate validation remain next-stage work.
