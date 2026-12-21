# Tracking performance regression (8.6, initial implementation)

`python -m scripts.benchmark_tracking --dataset reference.json --plan plan.json --machine-id workstation-1 --output baseline.json`

Repeat with the same arguments and a new output path, adding `--baseline baseline.json`. Exit 2 means regression; exit 0 means no configured regression. The plan format is the same as compare_trackers. Use development/validation data only. Each repetition (including warmups) persists tracking runs; use a dedicated benchmark database and budget disk space accordingly. No automatic cleanup or baseline promotion occurs.

Timing covers the entire comparison, including database, evaluation and Python allocation tracing. Effective FPS is total candidate-frame updates divided by elapsed time, not live tracker FPS. P95 is nearest-rank experiment duration, not frame latency. Peak memory is traced Python allocations only, not process RSS, native OpenCV or GPU memory. Run in isolation; machine-id is a user assertion, not hardware verification. Baselines require matching environment, experiment specification, repetitions and warmups. Source IDs are included in the specification, so recreated databases may be incompatible. Default thresholds: FPS drop 15%, mean/P95 increase 20%, Python peak increase 25%, quality drop 0.01 absolute, ID switch/fragmentation increase zero. Quality is compared per candidate using worst repetition; unavailable recovery is not zero. Thresholds are engineering defaults, not validated research criteria.

Remaining work: isolated per-frame tracker latency, process/GPU memory, hardware and DB configuration provenance, long-sequence matrix optimization, independent real-world benchmark and full integration verification. No schema or dependency change.


## Phase 8.6 Part 2 — Profiled replay and sparse long-sequence evaluation

The previous section documents the initial implementation. **The CLI now
defaults to schema 2**; the Python benchmark() API retains schema 1 by default
for no-argument callbacks. To use an old schema-1 baseline, explicitly pass
--legacy. For schema 2, build a fresh baseline on the same machine with the
same source evidence, plan, repeat count, warmups and profiling options.

### Create and compare a baseline

From the configured UBAAS project directory, install the unified requirements
(psutil is now an explicit direct dependency). No migration is needed.

```powershell
python -m scripts.benchmark_tracking --dataset reference.json --plan plan.json --machine-id workstation-1 --repeats 3 --warmups 1 --output baseline-v2.json
python -m scripts.benchmark_tracking --dataset reference.json --plan plan.json --machine-id workstation-1 --repeats 3 --warmups 1 --baseline baseline-v2.json --output comparison-v2.json
```

The dataset and plan are genuine local files with completed detector run IDs,
not the placeholder example. Use a dedicated test/benchmark database. Every
warmup and repetition creates persisted tracking runs, and a failed run may
leave already committed evidence. The destination is reserved before persistent
work; an existing destination is refused, a failed new report removed, and a
valid regression report retained (exit code 2). There is no deployment decision,
automatic baseline replacement, or automatic deletion of stored evidence.

### Measured scopes

- End-to-end effective FPS, mean experiment duration, nearest-rank P95
  experiment duration and traced Python allocation peak remain separate metrics.
- Instrument only the public TrackingService.update call (including wrapper
  validation and actual backend processing). Database reading/writing, source
  video decoding, observer callbacks, evaluation and report serialization are
  excluded from each frame duration. Empty detector frames count as updates.
  Timings are host-clock durations, not pure algorithm-kernel timing.
- For every candidate and reference sequence, capture exactly one timing per
  update. Each repeat records frame count, tracker-only effective FPS, mean,
  median, P95, P99, maximum, early-half and late-half average latency (ms).
  Candidate-wide figures pool frames (not means of FPS); early/late summaries of
  concatenated sequences follow sorted reference ID order. Per-sequence early/
  late means are descriptive diagnostics, not a proof of a memory leak.
- The process monitor samples own-process RSS through psutil every 50 ms by
  default (configurable --rss-interval, 0.01–1 s), and at the measurement
  boundaries. Sampled peak is a lower bound on the true instantaneous RSS
  peak. It includes resident Python/native pages, not other processes such as
  the PostgreSQL server and not GPU VRAM. Start and end RSS are reported.
- Optional --cuda-memory collects per-visible-CUDA-device PyTorch allocator
  peak allocated/reserved bytes. It synchronizes and resets allocator peak
  counters at measurement boundaries; use only in an isolated benchmark
  process. It does not measure total VRAM, GPU kernel latency, other libraries
  or other applications. Missing CUDA reports unavailable with no device
  values; disabled monitoring reports disabled. Current ByteTrack and BoT-SORT
  correspondence operations generally run on CPU. CUDA hardware verification
  is separate from mocked allocator tests and CPU-only execution.
- All measurements are made with Python allocation tracing on. Profiling,
  sampling and scheduling introduce overhead: compare like-for-like reports,
  not those numbers against uninstrumented production FPS. The environment
  records library versions, Python, platform, CPU counts, total RAM, thread
  settings and CUDA build/devices if requested. Machine ID and unchanged DB
  host/configuration/load remain researcher responsibilities. Run on an idle
  machine; use repeated evaluation rather than brittle wall-clock assertions.

### Regression policy

Schema-2 compares the legacy experiment-wide and quality metrics plus worst
repeat candidate FPS/mean/median/P95/P99 frame latency, sampled process peak RSS
and available CUDA allocator peaks. HOTA/IDF1 drops are absolute points, not
relative fractions. Defaults remain 15% FPS drop, 20% latency rise, 25% memory
rise, 0.01 absolute quality drop and zero added ID switches/fragmentations.
Profile settings, environment, experiment digest, repeat count and CUDA
availability/device identity must match. These are configurable engineering
tolerances, not scientific acceptance limits. First/last-half diagnostics do
not independently trigger regressions.

### Long-sequence evaluation

For small class-level global matrices the existing dense IDF1/HOTA implementation
is unchanged. Larger global problems retain exact per-frame IoUs, positive
global pair counts and alignment weights sparsely. The IDF1 maximum-weight
matching decomposes the positive bipartite graph into independent connected
components; unmatched/zero-weight pairs cannot improve the optimum. Each
component is solved with the same exact assignment objective; HOTA still
uses whole-sequence global association weights and one assignment per frame,
preserving the same 19 thresholds and sequence identity namespaces. Conditional
visibility IDF1 uses the same component solver.

The whole sequence is not split into independently scored clips. This avoids
allocating a dense global matrix for many unrelated identities. Limits remain:
250,000 cells for choosing the dense global path, 10,000,000 cells per frame
or connected identity component, and 1,000,000 sparse positive pairs per
counter. Very crowded/densely connected sequences can still exceed these
bounds, and inputs/frame audits are still held in memory. No claim of unlimited
streaming or arbitrary-size optimization is made. Synthetic parity and a
3,200-identity sequence verify the implemented path; real urban benchmark
measurements remain a separate research task.
