
## Phase 15.4 — Approved-label Eligibility
Added a read-only matching gate for current ACCEPT/CHANGE decisions and supplied approved annotation evidence. Checks review revision, project, video hash, tracks, category definition and exact interval. Reject/uncertain/skip/reopen never qualify. A successful match is not training authorization: trusted database adapter, annotation freshness, subject resolution, operational evidence and dataset quality checks remain required. No migration or dependency changes. Local reconstructed chapter 15 suite: 77 passed (20 new). Windows regression pending.

API: assess(queue, item_id, expected_revision=..., annotation=AnnotationEvidence(...)). Evidence is caller supplied, not authenticated. Reassess after any change; no durable permission. Exact timestamps deliberately fail closed. No automatic negative labels.
