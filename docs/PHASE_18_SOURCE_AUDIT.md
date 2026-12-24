# Source audit — Phase 17.8 to Phase 18

Static inspection of the supplied Git archive, not runtime verification.
Base commit: f124a785fa63185f49086b846ace9335a0229973.

| Capability | Existing implementation to reuse | Required GUI/application work |
|---|---|---|
| Startup & storage | `main.py`, `src/config/settings.py`, `src/database/connection.py`, `src/database/session.py` | Configuration diagnostics and test isolation first; desktop launch and app lifecycle later. |
| Project catalogue | `src/database/repositories/project_repository.py` (`create/get_by_id/get_all`) | Edit/archive/restore, validation and repository contracts; no full catalogue in this base. |
| Media import | `src/video/import_service.py::VideoImportService`, `storage.py`, `metadata.py`, `video_repository.py` | Copy/registration workflow, ownership, file identity, commit failure compensation, missing media/relink and archive. |
| Video playback | `src/video/playback.py::VideoPlaybackEngine`, `timestamp_navigation.py::VideoTimestampNavigator` | Real viewer, independent decoding/render scheduling, actual frame index and error handling. |
| Identity | `src/services/subject_service.py::SubjectService`, `track_service.py::TrackService`, `track_assignment_revision_service.py` | Interactive creation, explicit assignment, current revisions and archive/restore. |
| Geometry / editing | `bounding_box_service.py::BoundingBoxService`, `track_edit_service.py`, `track_state_service.py`, `track_integrity_service.py` | Screen/image transforms, start/end tools, atomic compound commands, keyframes, proposed interpolation and state controls. |
| Track history | `track_lifecycle_revision_service.py`, `track_topology_revision_service.py`, `track_state_revision_service.py`, `unified_revision_service.py` | Wire revision controls, history, conflict recovery. |
| Trajectory / calibration | `src/trajectory/`, `trajectory_calculation_service.py`, `trajectory_endpoint_service.py`, `trajectory_point_edit_service.py`, `trajectory_revision_service.py`, `calibrated_movement_service.py`, `src/gui/trajectory_view.py` | Interactive path, endpoints, calibration and region editor; enforce units and coordinate assumptions. |
| Ethogram | `src/annotation/ethogram.py`, `ethogram_service.py`, `src/gui/ethogram_editor.py` | Integrated editable class/definition/shortcut catalogue with revision rules. |
| Event workflow | `AnnotationSelectionService`, `ManualEventService`, `BehaviourRevisionService`, `TimelineService`, `BatchAnnotationService`, `EventMetadataService`, `ManualReviewService`, `ManualHistoryService` in src/services | Connect existing GUI selection/event/timeline/batch/metadata/review/history panels to current scope; independent concurrent event starts, edit/review controls. |
| SOCIAL/GROUP | `src/annotation/multi_subject.py`, `operational.py`, `multi_subject_event_service.py`, `segment_association_service.py` | Participant and evidence editing; enforce distinct operational definitions. |
| Detection | `src/detection/yolo_detector.py`, `yolo_config.py`, `src/services/detection_persistence_service.py`, `video_detection_pipeline.py` | Trusted model selection, range/device, progress, cancel, overlay proposals and run provenance. |
| Tracking | `src/tracking/bytetrack_tracker.py`, `botsort_tracker.py`, `tracking_service.py`, `src/services/tracking_persistence_service.py`, continuity/occlusion services | Assisted start, proposal review, tracking-run ID vs research track ID, corrections and identity assignment. |
| Re-ID | `src/reid/` with OSNet, extraction, gallery, matching, candidates, batch/review; `reid_persistence_service.py`, `reid_evaluation_service.py` | Trusted model profile and evidence review; never automatically establish identity from appearance similarity. |
| Behaviour models | `src/behaviour/pose_temporal.py`, `temporal_checkpoint.py`, `video_experiments.py`, `baselines.py`, `temporal_events.py`, `per_class_evaluation.py`, `prediction_provenance.py` | Model/range configuration and proposal display; individual duration models currently experimental; actual VideoMAE not implemented (R3D-18 compatible baseline). |
| Active learning | `src/learning/review_queue.py`, `priority.py`, `review_actions.py`, `eligibility.py`, `experiments.py` | Persistent reviewed queues and research workflow integrations, not merely synthetic demo results. |
| Dataset building | `src/datasets/manifest.py`, `extraction.py`, `preparation.py`, `splitting.py`, `leakage.py`, `distribution.py`, `versioning.py` | Approved selection, clip/pose generation, audited splitting, manifest/version and artifact browser. |
| Training & MLflow | `src/learning/orchestration.py::run_offline`, `mlflow_tracking.py::log_report`, `model_versions.py::ModelVersions` | Actual selected training plans, persistent model registry, provenance/approval policy, evaluation beyond offline synthetic. ModelVersions is process-local and not production inference authorization. |
| Analytics | `src/analysis/` frequency, subject, spatial, temporal, trajectory, social, research plots, validity | Scoped data and observation exposure, immutable export, visible methods/limitations; scientific validation remains external. |
| Packaging | Existing Python/PySide6 dependencies; no integrated desktop launcher in base | Installability and native runtime validation; Windows/Linux packaging and release testing following GUI acceptance. |

## High-priority risks

1. **Production/test mixing.** Missing root and tests-level conftest.py; settings
   calls dotenv with override=True. SessionLocal uses configured DATABASE_URL.
   In test_video_import_service.py, session_scope commits projects and simulated
   imported files. Full pytest must wait until 18.1 verifies isolation.
2. **Real media mismatch.** Existing test video metadata can describe fabricated
   content; never adopt test project IDs into researcher UI. Require real decoder,
   scoped catalogue and independent file checks.
3. **Qt native Windows diagnostic.** User previously observed COM exception
   0x8001010d in pytest-qt native setup, avoided in offscreen tests. Offscreen
   passes do not certify interactive Windows or Linux GUI. Native smoke and
   repeated GUI integration tests remain separate gates.
4. **Existing feature gaps.** Some ML components are synthetic/offline,
   process-local or experimental. Approval/workflow integration must be real and
   honest about capability; no hidden automatic model downloads or silent fallback.
5. **Data integrity.** Compound edits require transactional design; preserve
   validation, history and service ownership. UI tickets cannot replace optimistic
   DB revision checks. Approval is not scientific validation.
6. **Schema baseline.** The inspected migrations end at 1270a1e00001 according
   to user's Alembic output; the user already cleared research rows. Do not
   truncate anything or touch CVAT for Phase 18.0.
