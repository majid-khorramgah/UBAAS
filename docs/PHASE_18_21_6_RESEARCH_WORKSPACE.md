# Phase 18.21.6 — Consolidated correction candidate

Base: the user's actual Git archive, commit
`af4c608bcfdbf87276913f06598a996e1ae6eb4b` (18.21.5 + registration Hotfix 1).
This increment is a single installable package, not 20 independently ordered
patches. It is not a declaration that all backlog items have passed native
acceptance. The original FIX-001–148 IDs remain unchanged.

## Before installing

Close the desktop application. Keep the existing branch and committed
checkpoint. Use the package's checksum-verified installer; do not copy the
package root over the repository. Back up the production PostgreSQL database
and media separately before any migration. No model or media file is included
or overwritten by the installer.

One additional Alembic revision, `18216a1e0001`, adds a nullable researcher
description to videos. Existing data remain untouched; downgrade drops the
new field. Upgrade the isolated test database before pytest; only after test
acceptance and backup, upgrade production. Follow Phase 18.1 isolation
instructions. No schema stamp, truncation, automatic Git commit or push.

## Timeline: many edits before Apply

1. Open a registered video and a saved duration event with sufficient track
   coverage. Enter researcher and reason. Select the event.
2. Drag the start edge, end edge and body repeatedly, or change the operation
   selector and type a target time. Press Tab/Enter, switch operation or select
   another event to stage the numeric edit. Each completed valid gesture
   uses the latest staged interval. The whole coloured bar updates, not a ghost.
3. Example (seconds): 10–20 → resize start 12–20 → resize end 12–25 →
   move to 15–28 → resize start 14–28. The final draft is 14–28.
4. Select another saved event such as PHONE or TALK and repeat. Switch back
   to WALK: its previous draft remains. Filtering, zoom/pan, same-scope refresh
   and session-local video switching retain staged edits. Drafts are keyed
   by project/video, event ID and original revision.
5. Undo draft / Redo draft operates on session-local edits only. Cancel draft
   discards the selected event's staged changes (Escape during an active drag
   cancels that gesture instead). Discard all drafts asks for confirmation.
6. Apply selected commits the selected final interval. Apply all confirms and
   commits 1–100 different final event intervals in one transaction. One reason,
   segment policy and researcher apply to the selected batch. Recorded
   operational evidence must be explicitly reconfirmed for the revised
   intervals. Every successfully changed event gets one pending revision.
   Invalid/stale/locked/domain-conflicting requests must roll back all writes.
   Mixed-method drafts are not research observations until accepted.
7. Double-click an event to open the existing full annotation editor. If a
   timeline draft exists its interval is loaded. On the form, **Stage interval
   in timeline** transfers the time fields for the same saved event revision.
   Other form fields are not staged. Do not separately save the form while an
   interval draft exists. This is explicit two-way handoff, not automatic
   live synchronization of every form field. New-event creation remains the
   existing separately saved draft workflow.
8. Close warning: session-local correction drafts do not survive application
   exit. Apply them first. Persisted duration-start drafts retain their
   existing independent recovery workflow.

The authoritative service still checks event kind, bounds, original revision,
identity, category definition, segment, operational evidence and exclusivity.
An exclusive-group swap that cannot be accepted by safe sequential validation
inside a single transaction is refused, rather than bypassing domain rules.

## Other available controls

- **Projects**: search across names/description/city/country, sort and view details.
  File > Catalogue deletion receipts displays metadata-backed audit receipts.
  Archival remains reversible; permanent deletion of records with dependencies
  or physical media is deliberately not allowed. Empty hard-deleted records
  have receipts, not an automatic restore mechanism.
- **Videos**: Select a record; the panel displays dimensions/FPS/duration,
  frame count (viewer count when open; otherwise nominal estimate), codec and
  size. Metadata opens the full path, description, hash and revision. Edit
  details persists name/description. Import accepts multiple selected files
  and reports independent successes/failures. Identical hashed media in one
  project are refused; relink retains identical-content guard.
- **Canvas/Keyframes**: enable Click observed box to load for editing; choose
  an actual visible stored rectangle, edit the draft and explicitly correct
  it. Compare box revisions overlays amber/teal evidence on the actual source
  frame. Accept point only verifies an independent manual point without saving
  the proposed box; reserved points are protected.
- **Linked / frozen frame** dock: linked source frame or frozen reference
  frame, with independent zoom/pan. It does not open a second video.
- **Subjects**: New identity from canvas creates a video-local identity,
  without falsely claiming a box/track has been recorded. Start Track remains
  the combined box + track workflow.
- **Tracks**: Track details displays actual source, assignment, interval,
  capture frames, ending evidence and revision. Existing safe archived,
  split/merge and boundary-extension restrictions remain.
- **Trajectory**: Calibrated movement report accepts a validated calibration
  JSON and explicit GroundContactReview JSON containing the exact fields
  project_id, video_id, track_id, track_revision, contacts (list of
  {frame_number,x,y}), confirmed, reviewer_id and reason. No estimated centre
  is automatically interpreted as ground contact. No metric value is shown
  as available when the existing service cannot measure it.
- **Ethogram**: Bulk delete unused archived definitions offers only checked
  zero-dependency definitions, typed confirmation, revalidation and one
  transaction. Historical inputs/actual dependencies block deletion.
- **Quality dashboard**: Refresh findings; double-click track/event findings to
  navigate to the corresponding editor and source frame. Read-only report.
- **AI > Compare observed boxes using local OSNet**: select two distinct
  researcher tracks and two actual accepted box frames within the same
  registered video. Select a trusted local `.pt2` exported program, independently
  known expected SHA-256 and matching CPU/CUDA export device. Run bounded
  comparison using independently decoded source frames; an explicit local
  review report can record the cosine score, exact source/model/box revision
  provenance, decision and reason. Cosine is not an identity probability;
  it never assigns or merges research identities. Cancellation is cooperative
  between inference/decode operations. No checkpoint is downloaded or embedded.
  Real model performance and native integration are not certified here.
- Timeline draft operations now appear in configurable Edit commands as well
  as the dock. Existing committed cross-domain recovery remains explicit.

See the verification document, twenty-group assessment and complete FIX matrix
for remaining gaps. No scientific validation or native Windows acceptance is
claimed for the new increment.
