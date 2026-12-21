# Tracking performance regression (8.6, initial implementation)

`python -m scripts.benchmark_tracking --dataset reference.json --plan plan.json --machine-id workstation-1 --output baseline.json`

Repeat with the same arguments and a new output path, adding `--baseline baseline.json`. Exit 2 means regression; exit 0 means no configured regression. The plan format is the same as compare_trackers. Use development/validation data only. Each repetition (including warmups) persists tracking runs; use a dedicated benchmark database and budget disk space accordingly. No automatic cleanup or baseline promotion occurs.

Timing covers the entire comparison, including database, evaluation and Python allocation tracing. Effective FPS is total candidate-frame updates divided by elapsed time, not live tracker FPS. P95 is nearest-rank experiment duration, not frame latency. Peak memory is traced Python allocations only, not process RSS, native OpenCV or GPU memory. Run in isolation; machine-id is a user assertion, not hardware verification. Baselines require matching environment, experiment specification, repetitions and warmups. Source IDs are included in the specification, so recreated databases may be incompatible. Default thresholds: FPS drop 15%, mean/P95 increase 20%, Python peak increase 25%, quality drop 0.01 absolute, ID switch/fragmentation increase zero. Quality is compared per candidate using worst repetition; unavailable recovery is not zero. Thresholds are engineering defaults, not validated research criteria.

Remaining work: isolated per-frame tracker latency, process/GPU memory, hardware and DB configuration provenance, long-sequence matrix optimization, independent real-world benchmark and full integration verification. No schema or dependency change.
