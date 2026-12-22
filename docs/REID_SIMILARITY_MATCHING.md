## Phase 9.5 — Similarity Matching

- Read-only pairwise cosine comparison of retained appearance samples within one video and tracker session. Distinct track keys required; missing evidence rejected.
- Mean (default), maximum and top-k mean aggregation; k is capped at available pair count. Scores range from -1 to 1 and are not calibrated identity probabilities. No automatic linking, candidate ranking or subject mutation.
- Gallery model compatibility is inherited from the single-model gallery. Pairwise matrix uses O(n*m) memory; default gallery capacity is 20 samples per track. No new dependencies or migration.
- Verification: 17 new tests; matching plus gallery: 36 passed; all Re-ID: 119 passed, 1 skipped (optional real checkpoint), 1 PyTorch warning. Full Windows suite pending; expected 1651 passes with previous optional test enabled. No real-world accuracy claim.

Usage: `compare_tracks(gallery, first_key, second_key, strategy="top_k", top_k=3)` returns immutable score, pair count, strategy and track keys.
