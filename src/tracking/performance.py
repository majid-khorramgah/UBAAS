"""Repeatable end-to-end comparison benchmarks; no wall-clock assertions in unit tests."""
import hashlib
import json
import math
import platform
import statistics
import time
import tracemalloc
from importlib.metadata import version, PackageNotFoundError


def environment():
    packages = {}
    for name in ('ultralytics', 'torch', 'numpy', 'scipy', 'opencv-python', 'lap', 'sqlalchemy', 'psycopg'):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {'platform': platform.platform(), 'machine': platform.machine(),
            'processor': platform.processor(), 'python': platform.python_version(), 'packages': packages}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(',', ':')).encode()).hexdigest()


def _quality(report):
    rows = []
    for index, trial in enumerate(report['trials']):
        rank = next(r for r in report['ranking'] if r['trial_index'] == index)
        summary = trial['summary']
        rows.append({'hota': rank['macro_hota'], 'idf1': rank['macro_idf1'],
                     'identity_switches': summary['continuity']['identity_switches'],
                     'fragmentations': summary['continuity']['fragmentations'],
                     'recovery_rate': summary['recovery']['occlusion']['recovery_rate']})
    return rows


def benchmark(run, *, repeats=3, warmups=1, machine_id, clock=time.perf_counter):
    """Time full comparison (DB, evaluation and tracking); Python allocations only."""
    if type(repeats) is not int or not 1 <= repeats <= 20 or type(warmups) is not int or not 0 <= warmups <= 5:
        raise ValueError('Invalid repeat/warmup count')
    if not isinstance(machine_id, str) or not machine_id.strip():
        raise ValueError('Explicit machine identifier required')
    if tracemalloc.is_tracing():
        raise RuntimeError('Benchmark requires exclusive tracemalloc ownership')
    samples, peaks, qualities = [], [], []
    signature = None
    for i in range(warmups + repeats):
        tracemalloc.start()
        try:
            start = clock()
            report = run()
            elapsed = clock() - start
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        if not math.isfinite(elapsed) or elapsed <= 0:
            raise ValueError('Invalid elapsed time')
        spec = report['experiment']
        fingerprint = _digest(spec)
        frames = len(spec['candidates']) * sum(s['frame_count'] for s in spec['sources'].values())
        if not frames or len(report['trials']) != len(spec['candidates']):
            raise ValueError('Incomplete experiment')
        if signature is None:
            signature = fingerprint
        elif signature != fingerprint:
            raise ValueError('Experiment changed between repetitions')
        if i >= warmups:
            samples.append(elapsed)
            peaks.append(peak)
            qualities.append(_quality(report))
    ordered = sorted(samples)
    return {'schema_version': 1, 'scope': 'end_to_end_comparison_with_python_allocation_tracing',
            'experiment_sha256': signature, 'machine_id': machine_id, 'environment': environment(),
            'repeats': repeats, 'warmups': warmups, 'frame_updates_per_repeat': frames,
            'elapsed_seconds': samples, 'mean_seconds': statistics.mean(samples),
            'p95_seconds': ordered[math.ceil(.95 * len(ordered)) - 1],
            'effective_fps': frames * repeats / sum(samples), 'peak_python_bytes': max(peaks),
            'quality': qualities}


def regressions(baseline, current, *, speed_drop=.15, latency_increase=.20,
                memory_increase=.25, quality_drop=.01, count_increase=0):
    """Compare worst quality across repeats; reject incomparable environments."""
    for key in ('schema_version', 'scope', 'experiment_sha256', 'machine_id', 'environment',
                'repeats', 'warmups', 'frame_updates_per_repeat'):
        if baseline[key] != current[key]:
            raise ValueError(f'Incompatible baseline: {key}')
    for value in (speed_drop, latency_increase, memory_increase, quality_drop):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('Invalid regression threshold')
    if type(count_increase) is not int or count_increase < 0:
        raise ValueError('Invalid count threshold')
    issues = []
    def check(metric, old, new, limit, lower):
        if old is None or new is None:
            if old != new:
                issues.append({'metric': metric, 'baseline': old, 'current': new, 'reason': 'availability_changed'})
            return
        if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in (old, new)):
            raise ValueError('Invalid metric')
        if (old - new if lower else new - old) > limit + 1e-12:
            issues.append({'metric': metric, 'baseline': old, 'current': new, 'allowed_change': limit})
    for metric, fraction, lower in [('effective_fps', speed_drop, True), ('mean_seconds', latency_increase, False),
                                    ('p95_seconds', latency_increase, False), ('peak_python_bytes', memory_increase, False)]:
        check(metric, baseline[metric], current[metric], baseline[metric] * fraction, lower)
    a, b = baseline['quality'], current['quality']
    if len(a) != baseline['repeats'] or len(b) != current['repeats'] or not a or not a[0] or any(len(r) != len(a[0]) for r in a+b):
        raise ValueError('Invalid quality coverage')
    for i in range(len(a[0])):
        for metric in ('hota', 'idf1', 'recovery_rate', 'identity_switches', 'fragmentations'):
            lower = metric in ('hota', 'idf1', 'recovery_rate')
            def worst(rows):
                values = [r[i][metric] for r in rows]
                if any(v is None for v in values):
                    if not all(v is None for v in values):
                        raise ValueError('Inconsistent metric availability across repeats')
                    return None
                return (min if lower else max)(values)
            check(f'trial[{i}].{metric}', worst(a), worst(b), quality_drop if lower else count_increase, lower)
    return {'passed': not issues, 'regressions': issues}
