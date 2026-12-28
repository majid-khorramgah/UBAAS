# Phase 18.21.3 — Workspace correction and review tools

This cumulative integration candidate builds on 18.21.1 and 18.21.2. It preserves
the existing research services and the separation between proposals and confirmed data.
It is not a declaration that all 148 requests are completed.

## Researcher workflow

1. **Subjects:** select a video and a subject. Attributes accepts a JSON object of
   scalar researcher-defined values, with reason and version. Identity history
   shows the recorded changes. Split identity selects tracks and creates a new
   code; Merge into selects an existing active identity, reassigns all active
   source tracks and archives the source. It refuses annotation-linked source
   identities, outstanding project duration drafts, archived tracks or stale
   revisions. No events are silently relabeled. Historical assignment records
   are retained. Bulk attributes, deletion, and annotated identity migration
   remain outside this candidate.
2. **Keyframes:** select gap units (frames or seconds) or unlimited bracketed
   interpolation. For a 30 fps video, 10 seconds is 300 frames. Interpolation
   remains an assumption, and missing/uncertain brackets are refused. Choose
   preview and inspect the actual video. Floating controls at the proposed
   geometry offer Accept, Edit and Reject. The existing panel remains usable.
   The paired centre checkbox determines whether acceptance stores both box and
   centre; this is never silent or automatic.
3. **Track boundaries:** pause outside the selected track interval and draw a
   verified box. Use the Track panel or Research > Extend selected track at
   observed playhead box. An earlier observation extends the start; a later
   one extends the end and reopens an ended capture, except video-ended
   captures. The gap is not filled. Correct end classification operates on an
   existing endpoint; loss evidence must be separately reviewed. Boundary shrink
   is not supported.
4. **Timeline:** Manage lanes lets the researcher reorder with Up/Down, hide,
   lock interval editing and collapse lanes. Display preferences persist by
   project/video. They never delete events or change their scientific meaning.
   A neutral span is the authoritative track interval; green marks stored
   observed-box frame samples only. It is not proof of continuous presence.
   Choose Research > Batch edit visible timeline events to check events, select
   move or resize edge, enter a signed seconds offset, and preview before
   confirmation. Edits are atomic pending corrections, with no silent clipping.
   Operational events require individual evidence review.
5. **Revision comparison:** Select an event with at least two recorded revisions.
   Compare A/B intervals and changed fields, or seek original video at the
   recorded endpoints. There is one shared video viewer, not simultaneous comparison.
6. **Recovery:** Edit > Research recovery center. Choose a domain, operation,
   target and revision explicitly, queue commands, then confirm and give a
   reason. Existing domain validators govern every action; incompatible or
   stale commands roll back the entire batch. Track boundary box recovery is
   blocked; use capture correction instead. Ctrl+Alt+Z/Y opens the target
   chooser, not an implicit global chronological undo. Trajectory recovery
   creates compensating revisions. Behaviour restoration returns to pending.
7. **Overlays:** adjust opacity, font, point colour, width, visibility and path
   range. Preferences persist locally and are included in exported workspace
   profile JSON. Old appearance profiles without overlay settings remain valid.
8. **Continuity hypotheses:** Research > Review tracking continuity candidates
   opens completed tracking runs in the current video. Supply explicit camera
   gap and pixel distance thresholds and a valid recorded sampled frame range,
   or load a prior batch. Inspect previous/following source frames; approve,
   reject, mark uncertain, defer or reopen a candidate. The existing service
   persists candidate decisions and evidence fingerprints. This is geometry and
   time continuity only, not OSNet inference or identity assignment; the
   researcher must use subject assignment separately.

## Data and validation

The sole new migration is `18213a1e0001` (parent `18212a1e0001`).
It adds subject research attributes and an application-level subject workspace
decision journal. Existing data are preserved. A downgrade would discard the
newly introduced fields and journal; do not downgrade a live research database.
No checkpoints or new dependencies are bundled.

See verification instructions, the 148-entry traceability matrix, and the portable
test log. Integration and native desktop validation are pending on Windows with
the separate migrated test database, not the research database.
