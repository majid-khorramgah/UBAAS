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


def benchmark(run, *, repeats=3, warmups=1, machine_id, clock=time.perf_counter, profile=False, cuda=False, rss_interval=.05):
    """Time full comparison. Profiled run takes a frame-observer callback.

    Legacy no-argument run retains schema 1. Schema 2 includes frame timings
    and RSS (and opt-in CUDA allocator peaks).
    """
    if type(repeats) is not int or not 1 <= repeats <= 20 or type(warmups) is not int or not 0 <= warmups <= 5:
        raise ValueError('Invalid repeat/warmup count')
    if not isinstance(machine_id, str) or not machine_id.strip():
        raise ValueError('Explicit machine identifier required')
    if tracemalloc.is_tracing():
        raise RuntimeError('Benchmark requires exclusive tracemalloc ownership')
    if type(profile) is not bool or type(cuda) is not bool or (cuda and not profile):
        raise ValueError('CUDA profiling requires profile=True')
    if profile:
        from src.tracking.performance_profile import FrameTimings, ProcessMemory, CudaMemory, profiling_environment
        # Validate before any run; capture environment prior to timed work.
        ProcessMemory(rss_interval)
        profile_env = profiling_environment()
    samples, peaks, qualities, profiles = [], [], [], []
    signature = None
    for i in range(warmups + repeats):
        tracemalloc.start()
        try:
            if profile:
                timing = FrameTimings()
                with CudaMemory(cuda) as gpu, ProcessMemory(rss_interval) as rss:
                    start = clock()
                    report = run(timing.observe)
                    elapsed = clock() - start
                memory = rss.summary()
                gpu_memory = gpu.summary()
            else:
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
        if profile:
            profile_result = {'frame_timings': timing.summary(spec), 'process_memory': memory,
                              'cuda_memory': gpu_memory}
        if i >= warmups:
            if profile:
                profiles.append(profile_result)
            samples.append(elapsed)
            peaks.append(peak)
            qualities.append(_quality(report))
        # Do not retain a previous trial's full frame audit into the next repeat.
        del report, spec
    ordered = sorted(samples)
    result = {'schema_version': 1, 'scope': 'end_to_end_comparison_with_python_allocation_tracing',
            'experiment_sha256': signature, 'machine_id': machine_id, 'environment': environment(),
            'repeats': repeats, 'warmups': warmups, 'frame_updates_per_repeat': frames,
            'elapsed_seconds': samples, 'mean_seconds': statistics.mean(samples),
            'p95_seconds': ordered[math.ceil(.95 * len(ordered)) - 1],
            'effective_fps': frames * repeats / sum(samples), 'peak_python_bytes': max(peaks),
            'quality': qualities}
    if profile:
        result.update(schema_version=2, scope='profiled_comparison_with_python_allocation_tracing',
                      profile_config={'rss_interval_seconds': rss_interval, 'cuda_requested': cuda},
                      profiling_environment=profile_env, profiles=profiles)
    return result


def regressions(baseline, current, *, speed_drop=.15, latency_increase=.20,
                memory_increase=.25, quality_drop=.01, count_increase=0):
    """Compare worst quality across repeats; reject incomparable environments."""
    for key in ('schema_version', 'scope', 'experiment_sha256', 'machine_id', 'environment',
                'repeats', 'warmups', 'frame_updates_per_repeat'):
        if baseline[key] != current[key]:
            raise ValueError(f'Incompatible baseline: {key}')
    if baseline['schema_version'] not in (1, 2):
        raise ValueError('Unsupported baseline schema')
    if baseline['schema_version'] == 2:
        for key in ('profile_config', 'profiling_environment'):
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
    if baseline['schema_version'] == 2:
        a, b = baseline['profiles'], current['profiles']
        if len(a) != baseline['repeats'] or len(b) != current['repeats']:
            raise ValueError('Invalid profile repeat coverage')
        def relative(metric, old, new, fraction, lower=False):
            if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in (old, new)):
                raise ValueError('Invalid profile metric')
            check(metric, old, new, old * fraction, lower)
        candidate_count = len(baseline['quality'][0])
        for row in a + b:
            trial_rows = row['frame_timings']
            if (len(trial_rows) != candidate_count
                    or [t['trial_index'] for t in trial_rows] != list(range(candidate_count))):
                raise ValueError('Invalid profile trial coverage')
        for i in range(candidate_count):
            for metric, fraction, lower in [('tracker_fps', speed_drop, True),
                    ('mean_ms', latency_increase, False), ('median_ms', latency_increase, False),
                    ('p95_ms', latency_increase, False), ('p99_ms', latency_increase, False)]:
                def worst_profile(rows):
                    return (min if lower else max)(r['frame_timings'][i]['overall'][metric] for r in rows)
                relative(f'trial[{i}].{metric}', worst_profile(a), worst_profile(b), fraction, lower)
        relative('sampled_peak_rss_bytes',
                 max(r['process_memory']['sampled_peak_bytes'] for r in a),
                 max(r['process_memory']['sampled_peak_bytes'] for r in b), memory_increase)
        def device_signature(rows):
            return [(r['cuda_memory']['available'], r['cuda_memory']['reason'],
                     [(d['index'], d['name'], d['total_bytes']) for d in r['cuda_memory']['devices']])
                    for r in rows]
        if device_signature(a) != device_signature(b):
            raise ValueError('Incompatible baseline: CUDA device availability')
        for i, device in enumerate(a[0]['cuda_memory']['devices']):
            for metric in ('peak_allocated_bytes', 'peak_reserved_bytes'):
                relative(f'cuda[{device["index"]}].{metric}',
                         max(r['cuda_memory']['devices'][i][metric] for r in a),
                         max(r['cuda_memory']['devices'][i][metric] for r in b), memory_increase)
    return {'passed': not issues, 'regressions': issues}
