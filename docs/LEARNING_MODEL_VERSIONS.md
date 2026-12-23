

## Phase 15.8 — Model Approval, Versioning and Rollback

Adds a process-local, project/model-family scoped offline registry with immutable reports, SHA256 compatible with MLflow report tags, explicit registration, approval/rejection, activation and rollback, optimistic revisions and UTC decision history. Approval requires the configured F1 criterion; activation is separate. Rollback targets an older previously active approved version. No production authorization, persistent registry, MLflow registry integration, authenticated reviewers or real-data validation. Rejected versions remain historical. No dependency or migration changes.

Use ModelVersions(project_id, model_id), register(report, expected_revision=0, reviewer=..., reason=..., confirmed=True), then decide(version, action, ...) with current global revision. snapshot() returns revision, active version number, immutable versions. history() returns decisions. Scope is caller supplied; report provenance is not independently authenticated. Registry is lost on restart.
