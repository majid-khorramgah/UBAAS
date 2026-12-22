

## Phase 9.6 — Local trajectory continuity proposals (Part 1)

Adds immutable endpoint evidence and pending-only proposals for distinct tracks within one video and tracking session. Requires strictly increasing frame and time, caller-supplied positive time and pixel-distance limits, and actual first/last observations in a shared fixed-camera coordinate system. No appearance matching, identity assignment, automatic merging, persistence or review workflow. Thresholds require local calibration. This is a pairwise primitive, not a batch candidate generator.

Verification: 14 dedicated synthetic tests passed in the Linux environment. Full Windows regression remains pending. No dependency or schema changes.

## Phase 9.6 Part 2 — Batch local continuity candidates

`src.reid.candidate_batch` connects the pairwise proposal primitive to
immutable trajectory spans and a bounded batch report. The data are local
pseudonymous tracker fragments, not subject identities.

### Workflow

1. Supply chronological `TrackingResult` objects for one known fixed-camera
   slice of one video/tracking session.
2. `collect_track_spans(video_id, frames)` reads first/last detector-associated
   person observations and their track-box bottom-centre coordinates. It
   excludes predicted/unobserved observations and non-person classes. Direct
   detector observations in tentative and tracked states are retained,
   including explicitly occluded observations if there is direct detection
   evidence; this is geometry, not a claim of good visibility.
3. Construct a `CandidatePolicy` with project-specific time and image-space
   distance limits. Generate the batch from the spans.
4. Inspect pending proposals and measured gaps, distances, endpoint evidence,
   ranks, protocol and policy. The following review milestone will implement
   researcher decisions; this module does not change any track or subject.

```python
from src.reid import (
    CandidatePolicy, collect_track_spans, generate_continuity_candidates,
)

# tracking_results is a caller-provided iterable of actual TrackingResult
# objects from a single fixed-camera slice. Values below are illustrative,
# not scientifically validated thresholds.
spans = collect_track_spans(video_id=1, frames=tracking_results)
policy = CandidatePolicy(max_gap_seconds=2.0, max_distance_pixels=20.0)
batch = generate_continuity_candidates(spans, policy)
for row in batch.candidates:
    proposal = row.proposal
    print(row.rank, row.candidate_id, proposal.previous.key,
          proposal.following.key, proposal.gap_seconds,
          proposal.distance_pixels, proposal.status)
print(batch.eligible_count, batch.omitted_candidate_count)
```

### Validation and resource limits

- Track keys combine video ID, tracking session ID and tracker ID. A batch
  accepts one video/session; conflicting spans or mixed scopes are rejected.
  Empty input returns an empty report.
- Single-frame spans require identical endpoints; multi-frame spans require
  strictly increasing frame and timestamp. Overlapping or reversed intervals
  cannot produce proposals. The pairwise primitive also checks original frame
  order, time limit and image-space distance limit.
- The collector checks chronological frames, identical session/tracker/model
  names and frame dimensions. Those checks cannot prove pixel or camera
  provenance: the caller must split at camera/scene/location changes and
  provide a complete analysis slice, not arbitrary sampled fragments.
- Exact repeated spans are collapsed; conflicting spans sharing a key fail
  closed. A hash of protocol and canonical endpoints provides a deterministic
  candidate ID, independent of input order and rank. Different endpoint
  evidence produces a different ID. The ID is not a subject identity.
- Rank is lexicographic: smaller gap in seconds, then smaller distance in
  pixels, then source and destination tracker IDs. This is an inspection
  ordering, not a similarity probability, confidence or optimal assignment.
  Multiple competing proposals can share a source or destination.
- Default limits: 10,000 input spans (including duplicates), 100,000 pairs
  checked inside the positive time window, and 1,000 retained proposals.
  A sorted time-window scan avoids examining far-away pairs. Exceeding the
  input/pair budget fails without partial output, whereas the candidate cap
  retains the first ranked items and reports the omission count. Temporary
  proposal storage is bounded by the pair budget. The collector processes a
  stream and bounds the number of distinct spans; it does not retain frames.
- Batch diagnostics distinguish input/unique/duplicate spans, checked and
  rejected temporal-window pairs, eligible proposals and omitted candidates.
  Pairs outside the positive time window are not included in pair_checks.
- No appearance matching is performed by candidate generation. There is no
  automatic link, merge, subject assignment, approval, database persistence,
  image capture or GPU work. No model or dependency changes are required.
- Distances are bottom-centre distances in image pixels, not real-world
  distances or speed. Camera motion, perspective, occlusion, incomplete
  slices and sparse sampling can produce misleading proposals; thresholds
  require local calibration and researcher review.

The review queue is an immutable in-memory batch at this milestone. Durable
decisions, decision audit and integration into the researcher review UI are
future milestones. A pending proposal is not evidence of an established
identity.
