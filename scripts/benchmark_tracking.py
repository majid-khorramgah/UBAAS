"""Benchmark the saved-detection comparison pipeline and optionally check a baseline."""
import argparse
import json
from pathlib import Path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--machine-id', required=True)
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--warmups', type=int, default=1)
    p.add_argument('--baseline', type=Path)
    p.add_argument('--held-out-dataset', type=Path, action='append', default=[])
    for name, default in [('speed-drop', .15), ('latency-increase', .20), ('memory-increase', .25), ('quality-drop', .01)]:
        p.add_argument('--'+name, type=float, default=default)
    p.add_argument('--count-increase', type=int, default=0)
    a = p.parse_args(argv)
    from scripts.compare_trackers import load_plan
    from src.tracking.performance import benchmark, regressions
    from src.tracking.evaluation_reference import load_tracking_reference_dataset
    from src.services.tracking_comparison_service import TrackingComparisonService
    from src.database.connection import SessionLocal
    if a.output.exists():
        p.error('Output already exists')
    baseline = json.loads(a.baseline.read_text(encoding='utf-8')) if a.baseline else None
    sources, grids, options, window = load_plan(a.plan)
    dataset = load_tracking_reference_dataset(a.dataset)
    held = tuple(load_tracking_reference_dataset(x) for x in a.held_out_dataset)
    service = TrackingComparisonService(SessionLocal)
    report = benchmark(lambda: service.compare(dataset, sources, grids, options=options,
                                               recovery_window=window, held_out=held),
                       repeats=a.repeats, warmups=a.warmups, machine_id=a.machine_id)
    if baseline is not None:
        report['comparison'] = regressions(baseline, report, speed_drop=a.speed_drop,
            latency_increase=a.latency_increase, memory_increase=a.memory_increase,
            quality_drop=a.quality_drop, count_increase=a.count_increase)
    payload = json.dumps(report, indent=2, allow_nan=False)
    with a.output.open('x', encoding='utf-8') as f:
        f.write(payload+'\n')
    return 2 if not report.get('comparison', {}).get('passed', True) else 0


if __name__ == '__main__':
    raise SystemExit(main())
