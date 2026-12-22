# Phase 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification

## Acceptance boundary

Phase 9 delivers an engineering foundation for researcher-controlled
local continuity review, separate frame-derived appearance evidence and
versioned independent-reference evaluation. Three mandatory synthetic
integration tests exercise the existing production contracts across
subphases without changing production APIs or the database schema.

| Subphase | Software acceptance evidence |
| --- | --- |
| 9.1 — Extractor interface | Immutable observation/model provenance, bounded copied image crops, normalization and closed extractor checks |
| 9.2 — OSNet and PT2 export | Native architecture, strict checkpoint validation, numerical parity and actual PT2 loading; trusted pretrained checkpoint optional but not assumed verified |
| 9.3 — Appearance extraction | Matching original synthetic frames and detector crop geometry, filtered unobserved frames, 512-dimensional unit-normalized embeddings |
| 9.4 — Gallery | Bounded samples, scoped keys, same-model checks |
| 9.5 — Matching | Finite read-only same-session cosine scores, symmetry; scores are not calibrated identity probabilities |
| 9.6 — Candidate generation | Local directed time/geometry proposals, bounded retained queues; candidate source independent of appearance scores |
| 9.7 — Review | Explicit researcher decisions, revisions and conflicts; neither approval nor rejection applies a Subject ID |
| 9.8 — Persistence | Real PostgreSQL completed source slice, persisted candidates, restart and audit replay |
| 9.9.1–9.9.8 — Evaluation | Independent reference, retained queue metrics, ranking, development/validation policy comparison, failure analysis, bounded export/verification and persisted source provenance |
| 9.9.9 — Acceptance | Three cross-subphase tests plus JUnit evidence audit, preserving all previous tests |

## Acceptance execution (PowerShell)

Run from the project root with the existing environment and a configured
test PostgreSQL database. As with existing integration tests, use a dedicated
test database rather than production researcher data.

```powershell
python -m pytest tests/test_reid_phase_acceptance.py tests/test_reid_acceptance_verifier.py -q
$reidTests = Get-ChildItem tests/test_reid*.py | ForEach-Object { $_.FullName }
python -m pytest @reidTests -q -rs
python -m pytest tests/ -q -rs --junitxml=data/exports/phase_9_9_9_results.xml
python -m scripts.verify_reid_acceptance --junit data/exports/phase_9_9_9_results.xml
python -m alembic check
```

The XML report is a local generated artifact and is ignored by the existing
Git configuration. The auditor reads one bounded UTF-8 pytest JUnit file
and verifies counts, unique test identities, required workflow and checkpoint
test names, and the explicit reasons of any expected optional skips. It
requires at least the 2170-test baseline (2167 prior collection + three
mandatory workflow tests), not merely a focused run. Unknown skips, missing
required cases, failures, errors, malformed/inconsistent XML or a smaller
collection do not pass. A baseline count and known identities cannot prove
the exact entire collection was run; generate the evidence with the
unfiltered full-suite command above.

The report distinguishes:

- `software_acceptance`: passed or not_passed, conditional on the supplied
  evidence including required cases and the collection floor.
- `checkpoint_verification`: passed only when all eight named genuine
  checkpoint cases passed; pending when the only remaining cases are the
  explicitly allowed skips; not_passed otherwise.
- `research_validation`: not_assessed. These tests establish engineering
  properties, not scientific accuracy or generalizability.

The default command returns success with known optional checkpoint tests
pending, but not if required software evidence fails. Add
`--require-checkpoints` to make pending checkpoint tests fail the gate.
Malformed/unreadable input returns exit code 2. The JSON includes the input
file SHA-256 for evidence correlation, not an authenticated signature.
It does not run tests, download weights, alter the database or certify
scientific claims.

## Optional checkpoint verification on Windows

Seven existing opt-in YOLO tests require a genuine locally trusted YOLO
checkpoint; one OSNet export test requires the checkpoint and a trusted
expected SHA-256. These are environment variables, not new pip requirements.
Set the real local paths (illustrative filenames below) and the independently
trusted digest. Do not download arbitrary weights or substitute a random
fixture to clear a real-checkpoint gate.

```powershell
$env:UBAAS_YOLO_WEIGHTS = "E:\UBAAS\models\detection\yolo11n.pt"
# Optional: a suitable local sample image for real checkpoint inference
# $env:UBAAS_YOLO_SAMPLE_IMAGE = "E:\UBAAS\data\cache\sample.jpg"
$env:UBAAS_OSNET_WEIGHTS = "E:\UBAAS\models\reid\your_trusted_osnet_checkpoint.pth"
# Replace with the exact independently trusted 64-hex-character SHA-256:
$env:UBAAS_OSNET_WEIGHTS_SHA256 = "REPLACE_WITH_TRUSTED_SHA256"
```

`Get-FileHash -Algorithm SHA256 -Path $env:UBAAS_OSNET_WEIGHTS`
computes the actual digest for comparison with trusted provenance; the
computed digest alone does not establish the checkpoint's trustworthiness.
The OSNet source checkpoint must be compatible with the existing export
loader. A pre-exported PT2 is not the source checkpoint expected by this test.

After configuring known-good weights, repeat the full-suite command and run:

```powershell
python -m scripts.verify_reid_acceptance --junit data/exports/phase_9_9_9_results.xml --require-checkpoints
```

If weights are absent, leave the variables unset and preserve the explicit
pending status. If paths or digests are wrong or model inference fails, the
tests should fail, rather than quietly skipping. To remove local variables
set for these tests, use `Remove-Item Env:UBAAS_YOLO_WEIGHTS` and the
corresponding other environment-variable names after use.

## End-to-end tests and limitations

- A real native OSNet architecture with locally generated synthetic random
  feature tensors is exported to a temporary PT2 and actually loaded.
  Crops from deterministic artificial frames produce normalized embeddings,
  bounded gallery samples and read-only same-session similarity scores.
  No assertion is made that one synthetic crop depicts the same person.
- A synthetic PostgreSQL tracking run is paired with this appearance
  pipeline, independently regenerated geometry/time candidate batches,
  explicit review decisions deliberately contradicting an independent
  reference, evaluation, repeatable JSON/CSV export and manifest validation.
  Existing researcher Track/Subject relationships and tracking observations
  must remain unchanged.
- A capped held-out queue is evaluated with the original output limit.
  Test-split comparisons must be rejected without changing source data.
- Appearance scores remain separate from local time/geometry proposals.
  No appearance/geometry fusion, cross-video identification, persistent
  appearance embeddings, automatic subject linking, universal threshold,
  or real-data Re-ID accuracy has been established. The reference's
  slice alignment/independence remains the researcher's responsibility.
  Source provenance and manifest hashes are checksums, not authentication.
- Completion of the engineering gates permits proceeding to Phase 10.1
  Subject Lifecycle under the roadmap, while keeping pretrained-checkpoint
  and real-data research validation visibly outstanding wherever applicable.

No new dependencies, migrations, model artifacts or production algorithms
are introduced by this acceptance phase.
