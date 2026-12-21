# Phase 9.2 revised verification

Windows baseline: 1562 passed (9.1). Local CPU PyTorch 2.10.0: 44 focused tests passed in 3.95 s, one PyTorch non-writable buffer warning on parameter deserialization. 13 tests in test_reid_osnet.py, including three additional tests relative to initial 9.2. Synthetic exported networks only. Expected full total 1575; full suite, pretrained OSNet, CUDA and PyTorch 2.16 not tested. No schema or dependency changes.

## Part 2 — Pretrained checkpoint verification

The researcher independently confirmed 44 focused and 1575 full-suite tests
on Windows, PyTorch 2.16.0+cpu, for the preceding ExportedProgram revision.
A genuine upstream OSNet x1.0 MSMT17 checkpoint was then downloaded from the
Model Zoo link in the OSNet guide and checked using its locally observed
SHA-256. It contained 567 tensors: all 565 feature tensors were loaded and
only the two training classifier tensors were excluded.

Local Linux CPU PyTorch 2.6.0+cpu verification (isolated test PostgreSQL):

- 61 focused tests passed, including the real-checkpoint test.
- 1592 full-suite tests passed in 30.47 seconds.
- Alembic check reported no new upgrade operations.
- One unrelated AnyIO pytest deprecation warning.
- Strict graph export initially conflicted with Qt's import hook on this
  runtime; using explicit `strict=False` resolved it. Tensor validation and
  numerical parity remain mandatory.
- Three probes had maximum absolute error 0.0; cosine similarities were
  1.0, 1.0 and 0.9999998807907104. Adapter embedding norm was approximately 1.
- The exact observed manifest is `phase_9_2_osnet_export_torch26.json`.

This is CPU checkpoint and numerical export validation, not an urban Re-ID
accuracy benchmark. CUDA has not been tested. The preceding run predated the three additional repack tests.

### Final PyTorch 2.16.0+cpu verification

The original legacy container was rejected by the PyTorch 2.16 weights-only
loader. A separate 2.6.0 CPU tensor-only repack converted all 567 tensors to
ZIP format and verified exact equality on reload; provenance is recorded in
`phase_9_2_osnet_repack.json`. No unrestricted pickle was used. PyTorch 2.16
loaded the repacked checkpoint, retained every one of the 565 feature tensors
and exported the model on CPU using torch.export. The final measured manifest
is `phase_9_2_osnet_export.json`: maximum absolute error 0.0 for all three
probes, cosine similarity at least 0.999999821, embedding norm approximately 1.

Local Linux CPU PyTorch 2.16.0+cpu, torchvision 0.29.2+cpu, isolated PostgreSQL:

- 64 focused tests passed in 16.93 seconds.
- 1595 full-suite tests passed in 34.43 seconds, including real OSNet and YOLO
  checkpoint tests; 20 tests added above the confirmed Windows baseline.
- One unrelated AnyIO pytest deprecation warning in each run.
- Alembic check reported no new upgrade operations.

Without the optional OSNet checkpoint environment variables, expect 63 focused
passes plus one skip, and 1594 full-suite passes plus one skip if all other
tests (including the optional YOLO checkpoint test) are enabled and passing.
Windows testing of this new part remains the researcher's verification step.
