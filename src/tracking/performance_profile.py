"""Opt-in profiling of saved tracking updates and whole-process memory."""
from array import array
from collections import defaultdict
import math
import os
import statistics
from threading import Event, Thread

import psutil


def latency_summary(samples):
    """Nearest-rank quantiles; durations stored as integer nanoseconds."""
    if not samples or any(type(n) is not int or n <= 0 for n in samples):
        raise ValueError('Expected positive frame durations')
    ordered = sorted(samples)
    n = len(ordered)
    mean = statistics.mean(samples)
    half = max(1, n // 2)
    return dict(frame_count=n, tracker_fps=1e9 / mean, mean_ms=mean / 1e6,
                median_ms=statistics.median(ordered) / 1e6,
                p95_ms=ordered[math.ceil(.95*n)-1] / 1e6,
                p99_ms=ordered[math.ceil(.99*n)-1] / 1e6,
                max_ms=ordered[-1] / 1e6,
                first_half_mean_ms=statistics.mean(samples[:half]) / 1e6,
                last_half_mean_ms=statistics.mean(samples[-half:]) / 1e6)


class FrameTimings:
    """Chronological, compact per-candidate/per-reference latency samples."""
    def __init__(self):
        self.samples = defaultdict(lambda: array('Q'))
        self.last = {}

    def observe(self, trial, reference, frame, elapsed_ns):
        if (type(trial) is not int or trial < 0 or not isinstance(reference, str)
                or type(frame) is not int or frame < 0
                or type(elapsed_ns) is not int or elapsed_ns <= 0):
            raise ValueError('Invalid frame timing evidence')
        key = (trial, reference)
        if frame <= self.last.get(key, -1):
            raise ValueError('Frame timings must be strictly chronological')
        self.last[key] = frame
        self.samples[key].append(elapsed_ns)

    def summary(self, spec):
        sources = spec['sources']
        expected = {(i, ref) for i in range(len(spec['candidates'])) for ref in sources}
        if set(self.samples) != expected:
            raise ValueError('Incomplete frame timing coverage')
        trials = []
        for index in range(len(spec['candidates'])):
            combined = array('Q')
            sequences = {}
            for ref in sorted(sources):
                seq = self.samples[index, ref]
                if len(seq) != sources[ref]['frame_count']:
                    raise ValueError('Incomplete frame timing coverage')
                sequences[ref] = latency_summary(seq)
                combined.extend(seq)
            trials.append({'trial_index': index, 'overall': latency_summary(combined),
                           'sequences': sequences})
        return trials


class ProcessMemory:
    """Sample *this* process RSS, including native resident pages, not child DB/GPU."""
    def __init__(self, interval=.05, *, process=None):
        if type(interval) not in (int, float) or not math.isfinite(interval) or not .01 <= interval <= 1:
            raise ValueError('RSS interval must be in [0.01, 1] seconds')
        self.interval = interval
        self.process = process if process is not None else psutil.Process()
        self.stop = Event()
        self.error = None
        self.samples = 0
        self.peak = 0

    def _sample(self):
        rss = self.process.memory_info().rss
        if type(rss) is not int or rss <= 0:
            raise ValueError('Invalid RSS measurement')
        self.peak = max(self.peak, rss)
        self.samples += 1
        return rss

    def _worker(self):
        try:
            while not self.stop.wait(self.interval):
                self._sample()
        except Exception as exc:
            self.error = exc

    def __enter__(self):
        self.start = self._sample()
        self.thread = Thread(target=self._worker, name='ubaas-rss-sampler', daemon=True)
        self.thread.start()
        return self

    def __exit__(self, typ, value, tb):
        self.stop.set()
        self.thread.join()
        if typ is None:
            self.end = self._sample()
            if self.error is not None:
                raise RuntimeError('RSS sampling failed') from self.error

    def summary(self):
        return {'start_bytes': self.start, 'end_bytes': self.end, 'sampled_peak_bytes': self.peak,
                'sample_count': self.samples}


class CudaMemory:
    """Optional PyTorch allocator peaks; not whole-device VRAM or per-frame GPU time."""
    def __init__(self, enabled=False, *, cuda=None):
        self.enabled = enabled
        self.cuda = cuda
        self.devices = []
        self.reason = 'disabled'

    def __enter__(self):
        if not self.enabled:
            return self
        if self.cuda is None:
            import torch
            self.cuda = torch.cuda
        if not self.cuda.is_available():
            self.reason = 'cuda_unavailable'
            return self
        self.reason = None
        for i in range(self.cuda.device_count()):
            self.cuda.synchronize(i)
            self.cuda.reset_peak_memory_stats(i)
            self.devices.append({'index': i, 'name': self.cuda.get_device_name(i),
                                 'total_bytes': self.cuda.get_device_properties(i).total_memory,
                                 'start_allocated_bytes': self.cuda.memory_allocated(i),
                                 'start_reserved_bytes': self.cuda.memory_reserved(i)})
        if not self.devices:
            self.reason = 'cuda_unavailable'
        return self

    def __exit__(self, typ, value, tb):
        if typ is None:
            for d in self.devices:
                i = d['index']
                self.cuda.synchronize(i)
                d['peak_allocated_bytes'] = self.cuda.max_memory_allocated(i)
                d['peak_reserved_bytes'] = self.cuda.max_memory_reserved(i)

    def summary(self):
        return {'available': bool(self.devices), 'reason': self.reason, 'devices': self.devices}


def profiling_environment():
    import cv2
    import torch
    return {'logical_cpu_count': psutil.cpu_count(), 'physical_cpu_count': psutil.cpu_count(logical=False),
            'total_ram_bytes': psutil.virtual_memory().total,
            'psutil': psutil.__version__, 'torch_threads': torch.get_num_threads(),
            'torch_interop_threads': torch.get_num_interop_threads(), 'opencv_threads': cv2.getNumThreads(),
            'torch_cuda_version': torch.version.cuda,
            'thread_environment': {k: os.getenv(k) for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                                                            'OPENBLAS_NUM_THREADS', 'CUDA_VISIBLE_DEVICES')}}
