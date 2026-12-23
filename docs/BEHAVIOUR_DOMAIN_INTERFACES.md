# Behaviour domain interfaces

Use `BehaviourEventDraft(project_id, video_id, behaviour_category_id, start_time, end_time)` with optional subject, track, segment, confidence and notes. Times are seconds on the original video. Zero duration is permitted; detailed temporal semantics are deferred to 12.3.

`BehaviourDomainService(session).submit(draft)` delegates to the existing AnnotationService and returns an immutable snapshot. The caller commits or rolls back. The adapter does not infer identities beyond existing approved track assignment, and does not approve events. Existing database validation remains authoritative.

`eligible_for_training` is an approval gate, not a complete dataset eligibility check. Multi-subject semantics, ethogram versioning and review revisions are deferred to subsequent stages.


## Phase 12.4 extension

`MultiSubjectEventDraft` wraps a shared `BehaviourEventDraft` with explicit
distinct participant IDs and no scalar subject/track. Use
`MultiSubjectEventService` for submission and group-aware scoped reads.
See [multi-subject events](MULTI_SUBJECT_EVENTS.md). Existing single-event
interfaces remain unchanged.
