# Phase 18.21.2 — Cumulative Research Workspace Corrections

**Integration candidate, not an accepted production release.** Builds on the exact Phase 18.21 archive `c636826399c55c3886c7389a4dc07ffafeb1e3df` and includes all delivered Phase 18.21.1 source changes. The authoritative backlog ledger is [PHASE_18_21_2_FIX_MATRIX.csv](verification/PHASE_18_21_2_FIX_MATRIX.csv). Read the [previous workspace guide](PHASE_18_21_1_WORKSPACE_UPGRADE.md) for the retained features, then this guide for the new features.

## Research tracks and geometry

* Tracks: share a presentation colour by project-local subject (off by default); unassigned tracks retain individual colours. Switching the option does not change identities. Reopen an ended capture with an explicit reason; previous end evidence remains in the capture journal. Opening a track does not fabricate a new observation. Video-ended tracks cannot be reopened this way. Subsequent observed keyframes/end decisions create new capture revisions.
* Split/merge dialogs use the existing audited track topology service with expected revisions and explicit reasons. The operation may refuse tracks with boxes, states, trajectories, or incompatible events. There is deliberately no silent transfer or deletion of geometry.
* Batch interpolation: choose a first/last frame and a maximum bracket gap (or unlimited) and method. Preview at most 500 frames in one operation; inspect rows and select only verified proposals. Already occupied, out-of-range and uncertain frames are blocked. Existing predictions remain proposals until reviewed; acceptance is transactional, with an optional paired centre and stale-preview checks. A failure on any selected frame rolls back the selected set. No extrapolation or automatic overwrite of a manual point.
* Trajectory editor: current-frame point drag mode, explicit save confirmation, bottom-centre suggestion from accepted box, historical recovery and per-trajectory undo/redo. Overlay controls include opacity, label size, point radius/colour, and custom frame range. First/last stored point markers describe stored samples, not necessarily actual entry or exit.

## Definition catalogue

Definitions now carry optional `parent_code`, `event_kind` (any/point/state), `alternate_shortcuts` (up to three extra single ASCII letters/digits), and `custom_fields` (typed definition metadata). The base fields and immutable code remain unchanged. The hierarchy is project-scoped, checked for missing parents and cycles; imports insert parents before children. Existing definitions default to unrestricted event kind and empty metadata. New and corrected events retain their definition version and snapshot; a definition's permitted temporal kind is enforced during persistence. Never reinterpret an old reviewed label by changing its definition.

Custom metadata example:

```json
{"protocol":{"type":"text","value":"direct observation"},"minimum_samples":{"type":"integer","value":2},"visible":{"type":"boolean","value":true}}
```

These metadata describe the scientific definition, **not separate custom answers on individual annotation events**. The allowed types are text, number, integer and boolean. Definition changes require researcher/reason in the desktop workflow. Exported XLSX and CSV encode list/object values as JSON in each cell; JSON is the canonical exchange format. Earlier blank/example templates with the four required columns still work. Import by exported headers, select rows, inspect errors, choose conflict policy and confirm. No arbitrary spreadsheet column mapping, project identity export or independent template registry.

Archive/reactivate selected definitions together. Permanent deletion is available only for an archived unreferenced definition; inspect actual FK dependencies, historical event references and open duration drafts, type `DELETE <CODE>`, supply a reason. The deletion receipt contains the definition and its desktop revision history. Referenced behaviour definitions must be archived, not hard-deleted.

## Annotation / timeline / review

* Separate persistent duration drafts survive process restart for the same project/video/researcher. Start with a resolved identity and active category. Point-only definitions cannot start duration drafts. Restore after reopening the same scope and researcher; stop with the same identity and current category version. A stale definition/subject or incompatible interval is refused. Draft deletion and event persistence share a database transaction; an unsuccessful save leaves the draft recoverable. Drafts are not events, approved labels, or training data. Explicit discard drops only the uncommitted draft.
* Timeline: fit selected track/event, loop selected interval, optional playhead following, identity filter, separate track-coverage display, right-click event to edit/review and double-click to open the existing full form. Retains previous solid draft-bar and frame-seeking behavior. Mouse and form workflows still do not share every transient edit state; timeline lane preferences are not a fully persistent editor.
* Review: explicit approve/reject with evidence/reason; approve-and-advance; batch selection of up to 100 pending events, each checked, one transactional commit. History is readable text, with original revision entries preserved. Use Analysis > Research quality findings for counts and diagnostics, with severity filtering. Observed frame-sample subject-seconds deduplicate overlapping frames of the same subject and never fill gaps. This is a CFR sample metric, not verified continuous dwell time. A QC report is not scientific validation.

## Workspace

View > Customize workspace toolbar allows checked commands to remain visible and drag reordering. Save/Load workspace profile stores a JSON local presentation profile (dock state, toolbar, theme, font size). It contains no video, observations or database connection information. It does not configure every overlay, biological/research parameter, or shortcut profile; shortcut import/export is separate. Playback retains fixed speed presets and permits custom speed without changing source timestamps.

## Database migration

The cumulative package adds Phase 18.21.1 revision `18211a1e0001` and Phase 18.21.2 revision `18212a1e0001`. The latter adds desktop duration drafts, definition metadata and hierarchy constraints, capture decision history/revision, and a deletion-receipt snapshot. Existing research data are not reset, and no new checkpoint is required. Existing records receive conservative defaults. Test on the isolated database first. Back up production before applying a migration; downgrade removes the new metadata, capture decision history and drafts and must not be used as automatic rollback.

## Known incomplete requirements

The 148-row ledger distinguishes candidate implementation from partial, open, retained baseline, and cross-reference requirements. In particular, global atomic cross-domain undo/redo, robust multi-viewport/synchronized-video tools, AI/Re-ID returning-identity workflow, deletion of nonempty studies and physical media retention policy, subject merge/split and custom subject attributes, safe geometry redistribution in track topology edits, per-event custom fields, advanced template/column mapping, calibrated visual measurement, and complete shared timeline editing/visual revision comparison remain unfinished. Continue only after integration and native GUI acceptance; do not treat these as closed.
