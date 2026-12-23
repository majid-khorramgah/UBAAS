# Temporal behaviour events

Phase 12.3 derives event kind from existing persisted timestamps: equal timestamps represent an instantaneous observation; positive duration represents an interval. No schema change or inferred duration is required. `BehaviourEventDraft.instantaneous` and `.interval` provide explicit constructors. `active_at` uses exact video seconds for instants and half-open intervals [start, end); `overlaps` compares events within the same project and video. It is a temporal predicate, not an identity or semantic conflict detector. Adjacent intervals do not overlap. No tolerance, frame rounding, interpolation or automatic merging is applied.

Each occurrence remains a separate event through BehaviourDomainService and AnnotationService, including repeated labels and overlapping labels for the same subject and track. New events remain pending; existing ethogram snapshots are retained. The caller owns transactions. The existing video/track boundary validation remains authoritative. Multi-subject events, semantic conflict review, timeline rendering and scientific validation remain future phases. No new dependencies.


## Multiple participants (Phase 12.4)

The same instantaneous/interval semantics apply to a shared event. Individual
and shared events can overlap, repeat or occur sequentially without merging
identities or cloning a shared event per participant. See
[MULTI_SUBJECT_EVENTS.md](MULTI_SUBJECT_EVENTS.md).


## Phase 12.6 extension

New annotations may automatically associate with one fully containing
video-relative spatial segment. Ambiguous or boundary-crossing intervals stay
unassigned; no timestamps are clipped or shifted. See
[Segment association](SEGMENT_ASSOCIATION.md) for automatic/explicit point boundaries.

### Phase 12.7 revision-aware validation

Use the managed BehaviourRevisionService for new researcher decisions.
Explicit exclusive-group conflicts are checked against approved peers with
shared identity and half-open temporal overlap. Repeated and independent
behaviours remain valid. See [Validation and revisions](BEHAVIOUR_VALIDATION_REVISIONS.md).
