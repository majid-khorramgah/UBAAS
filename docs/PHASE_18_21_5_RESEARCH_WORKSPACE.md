# Phase 18.21.5 — Cumulative corrective increment

This is a source integration candidate on the actual Phase 18.21 base plus
18.21.1–18.21.4. It does not claim that all 148 requirements are complete.
The previous Windows run reported 4,469 passed, one symlink-permission skip,
and 67 passed subtests. This is predecessor evidence, not a result of 18.21.5.

## Research workflow

* **Edit → Keyboard shortcuts**: use semicolons between alternate bindings and
  commas between strokes (e.g. `Ctrl+K, Ctrl+R; F8`). Identical/prefix
  conflicts are rejected; import and export profiles, reset one or all commands.
  Behaviour shortcuts remain one ASCII letter/digit each with up to three
  alternatives. The Ethogram editor can prepare a reset to a recorded version
  or clear all keys, then save an audited definition revision.
* **Ethogram**: Save versioned Ethogram template creates a new definition-only
  JSON file, version 1 or a successor referencing the preceding checksum.
  Import that file into another project through the existing import dialog.
  SHA-256 detects content changes; it is not an authenticity signature or a
  central template registry. CSV/XLSX/JSON exchange remains supported. Check
  desired rows and choose reject, skip, or explicit update. The preview
  validates the selected final hierarchy, active shortcut collisions and
  immutable operational profiles. A key swap requiring intermediate invalid
  assignments is blocked; release the old key in an explicit earlier revision.
  All catalogue versions must still match when committing. Bulk metadata
  editing applies only a chosen supported field to checked definitions.
  Definition history displays changed fields side by side, with actor/reason/
  timestamp. Old event definition snapshots do not change.
* **Timeline**: Add Lane creates a reusable empty lane in the selected video.
  Reopening a video restores valid lane preferences (not drafts or observations);
  stale definition versions, missing subjects and changed track assignments are
  omitted until explicitly re-added. Clear creation lanes only changes local
  layout. Use Research → Fit entire video in timeline; Set timeline target by
  frame (zero-based); or Transfer timeline draft to annotation form. The last
  action explicitly replaces the current form, preserves the unsaved interval,
  clears the timeline creation draft and does not write an event. Review scope,
  identity, category, notes and evidence before pressing Save in the form.
* **Coverage**: green ranges are actual saved box frames; the neutral interval
  is the track span, not verified continuous presence. Double-click a coverage
  row to jump to the nearest observed frame and load the box editor. The
  selected track is shaded even without a selected event. You can load/edit
  geometry and choose Save corrected observed box from its context menu.
* **Trajectories**: choose a derived centre, a bottom-centre suggestion, or
  manually verified image-plane coordinates. Existing points are not
  overwritten. Bottom centre is not a calibrated or verified ground-contact
  measurement; confirm evidence and task-appropriate calibration.
* **Merge pending durations**: select an unlocked ordinary pending duration;
  right-click Merge compatible pending durations. Only matching scoped
  single-identity, non-operational, touching/overlapping intervals with equal
  category, definition, notes, confidence and segment can merge. The first
  record is expanded, the second is explicitly rejected as superseded and
  retained with lineage. Both operations are transactional. This is not a
  physical delete, nor is rejection a general-purpose archive mechanism.
* **Close Track drafts**: finish a capture with a reviewed final box. After
  finishing, choose to review open durations or use the Annotation panel's
  Close track drafts at confirmed end. Confirm that each behaviour continued
  through that actual final frame; valid selected researcher drafts close
  atomically as pending events. An unobserved/lost boundary requires reviewing
  each behaviour at a verified frame rather than fabricating an end.
* **Selection**: explicit identity is remembered for quick annotation. Explicit
  form reload can restore it only when the identity and revisions match.
  Clear forgets the remembered selection. The full form remains frame-bound.
* **Time**: set display precision/clock format using existing playback controls;
  the timeline ruler follows the preference. Frame-to-time conversion is
  nominal FPS, with no rounding of saved event seconds.

## Scope and compatibility

No additional migration, dependency or model download is required for 18.21.5
over fully migrated 18.21.4. Expected Alembic head is `18213a1e0001`.
No change is made to production data during source installation.

Remaining hard problems include dependency-safe nonempty catalogue deletion,
true global chronological undo/redo, arbitrary topology transfer, synchronized
derived point replacement, fully shared/live bidirectional annotation drafts,
independent multi-video viewports, real ReID suggestion integration, and native
long-video stress acceptance. See the exact 148-item matrix and remaining
register. Existing safe restrictions stay in place. Do not remove protections
to close a backlog row.

See [verification](verification/PHASE_18_21_5.md).
