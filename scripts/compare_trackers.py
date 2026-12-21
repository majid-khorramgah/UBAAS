"""Run bounded saved-detection comparison from a JSON experiment plan."""
import argparse
import json
from pathlib import Path
import sys


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate plan key: {key}')
        result[key] = value
    return result


def _invalid(value):
    raise ValueError(f'Invalid JSON constant: {value}')


def load_plan(path):
    plan = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_pairs, parse_constant=_invalid)
    if not isinstance(plan, dict) or not {'sources', 'grids'} <= set(plan) or set(plan) - {
            'sources', 'grids', 'evaluation_options', 'recovery_window'}:
        raise ValueError('Plan must contain sources, grids and only supported optional keys')
    from src.tracking.evaluation import TrackingEvaluationOptions
    options = plan.get('evaluation_options', {})
    if not isinstance(options, dict):
        raise ValueError('evaluation_options must be an object')
    return plan['sources'], plan['grids'], TrackingEvaluationOptions(**options), plan.get('recovery_window', 5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', required=True, type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--held-out-dataset', action='append', default=[], type=Path)
    args = parser.parse_args(argv)
    from src.database.connection import SessionLocal
    from src.tracking.evaluation_reference import load_tracking_reference_dataset
    from src.services.tracking_comparison_service import TrackingComparisonService
    created = False
    try:
        sources, grids, options, window = load_plan(args.plan)
        dataset = load_tracking_reference_dataset(args.dataset)
        held_out = tuple(load_tracking_reference_dataset(p) for p in args.held_out_dataset)
        # Refuse an existing output before starting any persistent runs.
        with args.output.open('x', encoding='utf-8') as out:
            created = True
            report = TrackingComparisonService(SessionLocal).compare(
                dataset, sources, grids, options=options, recovery_window=window, held_out=held_out)
            json.dump(report, out, indent=2, allow_nan=False)
            out.write('\n')
    except BaseException as exc:
        if created:
            args.output.unlink(missing_ok=True)
        if not isinstance(exc, Exception):
            raise
        print(f'Comparison failed: {exc}. Previously committed tracking evidence may remain.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
