"""Bounded deterministic parameter grids and sequence-macro ranking."""
from itertools import product
from math import fsum, isfinite
from src.tracking.bytetrack_config import ByteTrackConfig
from src.tracking.botsort_config import BoTSortConfig


def parameter_grid(tracker, axes, *, limit=128, class_id=0):
    if tracker not in ('bytetrack', 'botsort'):
        raise ValueError('Unknown tracker')
    if type(limit) is not int or not 1 <= limit <= 1024:
        raise ValueError('Invalid grid limit')
    allowed = {'track_high_thresh','track_low_thresh','new_track_thresh','track_buffer','match_thresh','fuse_score'}
    if tracker == 'botsort':
        allowed.add('gmc_method')
    if not isinstance(axes, dict) or set(axes)-allowed:
        raise ValueError('Unsupported parameter axis')
    keys = sorted(axes)
    count = 1
    for key in keys:
        values = axes[key]
        if not isinstance(values, (list, tuple)) or not values:
            raise ValueError('Empty or invalid axis')
        count *= len(values)
        if count > limit:
            raise ValueError('Grid exceeds limit')
    cls = ByteTrackConfig if tracker == 'bytetrack' else BoTSortConfig
    base = {'emit_lifecycle': True, 'class_id': class_id}
    if tracker == 'botsort':
        base['gmc_method'] = 'none'
    configs = []
    for values in product(*(axes[k] for k in keys)):
        config = cls(**(base | dict(zip(keys, values))))
        if config not in configs:
            configs.append(config)
    return tuple(configs)


def rank_trials(trials):
    """Equal weight per sequence; HOTA then IDF1, then stable trial index."""
    if not trials or len({len(trial) for trial in trials}) != 1:
        raise ValueError('Trials must have equal nonempty sequence coverage')
    rows = []
    for index, reports in enumerate(trials):
        if not reports:
            raise ValueError('Empty trial')
        scores = [(r.metrics.overall.hota.hota, r.metrics.overall.identity.idf1) for r in reports]
        if any(not isfinite(x) or not 0 <= x <= 1 for pair in scores for x in pair):
            raise ValueError('Invalid metric')
        rows.append({'trial_index':index, 'macro_hota':fsum(x[0] for x in scores)/len(scores),
                     'macro_idf1':fsum(x[1] for x in scores)/len(scores)})
    return sorted(rows, key=lambda r:(-r['macro_hota'],-r['macro_idf1'],r['trial_index']))
