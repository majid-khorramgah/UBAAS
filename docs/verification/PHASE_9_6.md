

## Phase 9.6 — Local trajectory continuity proposals (Part 1)

Adds immutable endpoint evidence and pending-only proposals for distinct tracks within one video and tracking session. Requires strictly increasing frame and time, caller-supplied positive time and pixel-distance limits, and actual first/last observations in a shared fixed-camera coordinate system. No appearance matching, identity assignment, automatic merging, persistence or review workflow. Thresholds require local calibration. This is a pairwise primitive, not a batch candidate generator.

Verification: 14 dedicated synthetic tests passed in the Linux environment. Full Windows regression remains pending. No dependency or schema changes.
