"""Replay identical saved detections; tune only on development/validation."""
from dataclasses import asdict
from src.tracking.comparison import parameter_grid, rank_trials
from src.tracking.evaluation_reference import TrackingReferenceDataset


class TrackingComparisonService:
    def __init__(self, session_factory):
        from src.services.tracking_persistence_service import TrackingPersistenceService
        from src.services.tracking_evaluation_service import TrackingEvaluationService
        self.persistence = TrackingPersistenceService(session_factory)
        self.evaluation = TrackingEvaluationService(session_factory)

    def compare(self, dataset, sources, grids):
        if not isinstance(dataset, TrackingReferenceDataset) or dataset.split not in ('development','validation'):
            raise ValueError('Tuning requires development or validation data, never test')
        if set(sources) != {r.reference_id for r in dataset.sequences} or any(type(v) is not int or v <= 0 for v in sources.values()):
            raise ValueError('Provide one detection run per reference')
        if not isinstance(grids, dict) or set(grids) != {'bytetrack','botsort'}:
            raise ValueError('Both tracker grids required')
        candidates = [(name,c) for name in sorted(grids) for c in parameter_grid(name,grids[name])]
        if len(candidates)*len(dataset.sequences)>256:
            raise ValueError('Experiment exceeds 256 runs')
        from src.tracking.tracker_factory import create_tracker
        trials, reports = [], []
        for name, config in candidates:
            current = []
            for ref in dataset.sequences:
                summary = self.persistence.run_saved_frames(sources[ref.reference_id], create_tracker(name,config),
                    range(ref.frames[0].frame_index,ref.frames[-1].frame_index+1,ref.frame_step), frame_step=ref.frame_step)
                current.append(self.evaluation.evaluate_run(summary.state.run_id,dataset,ref.reference_id))
            reports.append(current)
            trials.append({'tracker':name,'configuration':asdict(config),'reports':[asdict(r) for r in current]})
        return {'schema_version':1,'dataset_sha256':dataset.content_sha256,'split':dataset.split,
                'ranking_protocol':'sequence-macro HOTA then IDF1; fixed-camera baseline',
                'trials':trials,'ranking':rank_trials(reports)}
