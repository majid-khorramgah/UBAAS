"""Provenance-checked, bounded replay and development-only tracker tuning."""
from contextlib import nullcontext
from dataclasses import asdict
from math import fsum, isfinite

from sqlalchemy import text

from src.detection.evaluation_reference import canonical_sha256
from src.database.models import DetectionRun, Video
from src.database.repositories import DetectionRepository
from src.services._tracking_comparison_frames import VerifiedVideoFrames
from src.services.tracking_evaluation_service import TrackingEvaluationReport
from src.services.tracking_reference_service import TrackingReferenceService
from src.tracking.comparison import parameter_grid, rank_trials
from src.tracking.continuity import analyze_tracking_continuity
from src.tracking.evaluation import TrackingEvaluationOptions, evaluate_tracking
from src.tracking.evaluation_reference import (
    TrackingReferenceDataset, validate_disjoint_tracking_datasets,
)
from src.tracking.occlusion import BANDS, analyze_tracking_occlusion


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def summarize_diagnostics(diagnostics):
    """Pool counts, not percentages; identity namespaces remain per sequence."""
    continuity = [d['continuity']['overall'] for d in diagnostics]
    fields = ('reference_tracks', 'prediction_tracks', 'tp', 'fp', 'fn',
              'identity_switches', 'fragmentations', 'absence_only_recoveries',
              'mostly_tracked', 'partially_tracked', 'mostly_lost', 'never_tracked')
    pooled = {key: sum(c[key] for c in continuity) for key in fields}
    tp, fp, fn = (pooled[k] for k in ('tp', 'fp', 'fn'))
    pooled.update(precision=_ratio(tp, tp + fp), recall=_ratio(tp, tp + fn),
                  mota=None if not tp + fn else 1 - (fp + fn + pooled['identity_switches']) / (tp + fn),
                  mean_matched_iou=_ratio(fsum(c['tp'] * (c['mean_matched_iou'] or 0)
                                               for c in continuity), tp))
    visibility = {}
    for band in BANDS:
        totals = {k: sum(d['occlusion']['visibility'][band][k] for d in diagnostics)
                  for k in ('reference_samples', 'matched_samples', 'conditional_idtp',
                            'conditional_idfp', 'conditional_idfn')}
        totals['recall'] = _ratio(totals['matched_samples'], totals['reference_samples'])
        totals['conditional_idf1'] = _ratio(2 * totals['conditional_idtp'],
                                          totals['reference_samples'] + totals['matched_samples'])
        visibility[band] = totals
    recovery = {}
    for kind in ('occlusion', 'missed_track'):
        summaries = [d['occlusion']['summary'][kind] for d in diagnostics]
        totals = {k: sum(s[k] for s in summaries) for k in ('episodes', 'eligible', 'recovered', 'censored')}
        same = sum(e['kind'] == kind and e['outcome'] == 'same_id'
                   for d in diagnostics for e in d['occlusion']['episodes'])
        totals.update(same_id=same, recovery_rate=_ratio(totals['recovered'], totals['eligible']),
                      identity_preservation_rate=_ratio(same, totals['recovered']),
                      same_id_recovery_rate=_ratio(same, totals['eligible']),
                      mean_recovery_delay_seconds=_ratio(
                          fsum(s['recovered'] * (s['mean_recovery_delay_seconds'] or 0)
                               for s in summaries), totals['recovered']))
        recovery[kind] = totals
    return {'continuity': pooled, 'visibility': visibility, 'recovery': recovery}


class TrackingComparisonService:
    def __init__(self, session_factory):
        from src.services.tracking_persistence_service import TrackingPersistenceService
        self.session_factory = session_factory
        self.persistence = TrackingPersistenceService(session_factory)
        self.reference_service = TrackingReferenceService(session_factory)

    def _preflight(self, dataset, sources, needs_images):
        """Validate every source in one read-only DB snapshot before any writes."""
        evidence = {}
        with self.session_factory() as session, session.begin():
            session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            repo = DetectionRepository(session)
            for ref in dataset.sequences:
                source = session.get(DetectionRun, sources[ref.reference_id])
                if source is None or source.status != 'completed':
                    raise ValueError("Comparison requires completed detection runs")
                if source.video_id != ref.video_id or source.source_sha256 != ref.source_sha256:
                    raise ValueError("Reference and detection source video/hash differ")
                video = session.get(Video, source.video_id)
                cls = ref.classes[0]
                hashes, previous = {}, None
                for frame in ref.frames:
                    result = repo.get_result(source.id, frame.frame_index)
                    if result is None:
                        raise ValueError(f"Missing stored detection frame {frame.frame_index}")
                    if (result.frame_width, result.frame_height) != (frame.frame_width, frame.frame_height):
                        raise ValueError("Reference and detection dimensions differ")
                    if previous is not None and result.timestamp <= previous:
                        raise ValueError("Stored timestamps must strictly increase")
                    if any((d.class_id == cls.class_id) != (d.class_name == cls.class_name)
                           for d in result.detections):
                        raise ValueError("Reference and detection class taxonomy differs")
                    previous = result.timestamp
                    hashes[frame.frame_index] = canonical_sha256(asdict(result))
                if needs_images and (source.timestamp_basis != 'nominal_fps' or not video.fps
                                     or not isfinite(video.fps) or video.fps <= 0):
                    raise ValueError("GMC requires original video and nominal FPS timestamps")
                evidence[ref.reference_id] = {
                    'run_id': source.id, 'reference_sha256': ref.content_sha256,
                    'source_sha256': source.source_sha256,
                    'detection_sha256': canonical_sha256(list(hashes.items())),
                    'frame_count': len(hashes), 'timestamp_basis': source.timestamp_basis,
                    'hashes': hashes, 'path': video.file_path, 'fps': video.fps,
                }
        if needs_images:
            for ref in dataset.sequences:
                record = evidence[ref.reference_id]
                with self._reader(ref, record) as reader:
                    # Decode and validate the exact frames before writing any experiment run.
                    with self.session_factory() as session, session.begin():
                        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
                        repo = DetectionRepository(session)
                        for frame in ref.frames:
                            result = repo.get_result(record['run_id'], frame.frame_index)
                            self._check_frame(record, result, frame.frame_index)
                            reader.read(result)
        return evidence

    @staticmethod
    def _reader(ref, record):
        return VerifiedVideoFrames(record['path'], record['source_sha256'],
                                   record['fps'], ref.frames[-1].frame_index)

    @staticmethod
    def _check_frame(record, result, index):
        if (result is None or result.frame_index != index
                or canonical_sha256(asdict(result)) != record['hashes'].get(index)):
            raise ValueError("Saved detection evidence changed after preflight")

    def compare(self, dataset, sources, grids, *, options=None, recovery_window=5, held_out=(), frame_observer=None):
        if frame_observer is not None and not callable(frame_observer):
            raise TypeError('frame_observer must be callable')
        if not isinstance(dataset, TrackingReferenceDataset) or dataset.split not in ('development', 'validation'):
            raise ValueError('Tuning requires development or validation data, never test')
        if len(dataset.sequences[0].classes) != 1 or any(not r.box_count for r in dataset.sequences):
            raise ValueError('Comparison requires one class and nonempty reference evidence per sequence')
        if not isinstance(sources, dict) or set(sources) != {r.reference_id for r in dataset.sequences} or any(
                type(v) is not int or not 1 <= v <= 2**63-1 for v in sources.values()):
            raise ValueError('Provide one detection run per reference')
        if not isinstance(grids, dict) or set(grids) != {'bytetrack', 'botsort'}:
            raise ValueError('Both tracker grids required')
        if options is None:
            options = TrackingEvaluationOptions()
        if not isinstance(options, TrackingEvaluationOptions):
            raise TypeError('Expected TrackingEvaluationOptions')
        if type(recovery_window) is not int or not 1 <= recovery_window <= 10000:
            raise ValueError('Recovery window must be in [1, 10000] sampled frames')
        held_out = tuple(held_out)
        if any(not isinstance(h, TrackingReferenceDataset) or h.split != 'test' for h in held_out):
            raise ValueError('Held-out manifests must be test datasets')
        validate_disjoint_tracking_datasets(dataset, *held_out)
        class_id = dataset.sequences[0].classes[0].class_id
        candidates = [(name, c) for name in sorted(grids)
                      for c in parameter_grid(name, grids[name], class_id=class_id)]
        if len(candidates) * len(dataset.sequences) > 256:
            raise ValueError('Experiment exceeds 256 runs')
        if len(candidates) * sum(len(r.frames) for r in dataset.sequences) > 1000000:
            raise ValueError('Experiment exceeds one million sampled-frame updates')
        needs_images = any(getattr(c, 'gmc_method', 'none') != 'none' for _, c in candidates)
        evidence = self._preflight(dataset, sources, needs_images)
        public_sources = {key: {k: v for k, v in record.items() if k not in ('hashes', 'path', 'fps')}
                          for key, record in evidence.items()}
        specification = {'dataset_sha256': dataset.content_sha256, 'split': dataset.split,
                         'held_out_sha256': sorted(h.content_sha256 for h in held_out),
                         'sources': public_sources, 'options': asdict(options), 'recovery_window': recovery_window,
                         'candidates': [{'tracker': name, 'configuration': asdict(c)} for name, c in candidates]}
        from src.tracking.tracker_factory import create_tracker
        trials, reports = [], []
        for trial_index, (name, config) in enumerate(candidates):
            current, diagnostics = [], []
            for ref in dataset.sequences:
                record = evidence[ref.reference_id]
                image_based = getattr(config, 'gmc_method', 'none') != 'none'
                with (self._reader(ref, record) if image_based else nullcontext(None)) as reader:
                    def frame_provider(result):
                        self._check_frame(record, result, result.frame_index)
                        return reader.read(result) if reader is not None else None

                    tracker = create_tracker(name, config)
                    try:
                        summary = self.persistence.run_saved_frames(
                            record['run_id'], tracker, (f.frame_index for f in ref.frames),
                            frame_step=ref.frame_step, frame_provider=frame_provider,
                            frame_observer=(None if frame_observer is None else
                                            lambda index, elapsed: frame_observer(
                                                trial_index, ref.reference_id, index, elapsed)))
                    finally:
                        if not tracker.is_closed:
                            tracker.close()
                prepared = self.reference_service.prepare_run(summary.state.run_id, ref)
                metrics = evaluate_tracking(ref, prepared.results, options)
                current.append(TrackingEvaluationReport(
                    1, dataset.dataset_id, dataset.dataset_version, dataset.split, dataset.content_sha256,
                    ref.origin, prepared.run, prepared.excluded_frame_count, metrics))
                diagnostics.append({
                    'reference_id': ref.reference_id,
                    'continuity': asdict(analyze_tracking_continuity(ref, prepared.results, options)),
                    'occlusion': analyze_tracking_occlusion(ref, prepared.results, options,
                                                           recovery_window=recovery_window),
                })
            reports.append(current)
            trials.append({'tracker': name, 'configuration': asdict(config),
                           'reports': [asdict(r) for r in current], 'diagnostics': diagnostics,
                           'summary': summarize_diagnostics(diagnostics)})
        ranking = rank_trials(reports)
        return {'schema_version': 2, 'dataset_sha256': dataset.content_sha256, 'split': dataset.split,
                'ranking_protocol': 'sequence-macro HOTA then IDF1; stable candidate index',
                'result_scope': 'tuning only; not independent test performance or deployment approval',
                'experiment_sha256': canonical_sha256(specification), 'experiment': specification,
                'trials': trials, 'ranking': ranking, 'best_trial_index': ranking[0]['trial_index']}
