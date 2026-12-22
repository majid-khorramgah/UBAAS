"""Export local continuity evaluation from an explicit source-span JSON file."""
import argparse
from dataclasses import asdict
import json
import sys
from pathlib import Path

from src.reid import (
    CandidatePolicy, TrackEndpoint, TrackKey, TrackSpan,
    build_candidate_policy_grid, generate_continuity_candidates, load_reference_dataset,
    build_research_evaluation_report, export_evaluation_report, verify_evaluation_export,
)

MAX_SOURCE_BYTES = 16 * 1024 * 1024


def _unique(items):
    result={}
    for key,value in items:
        if key in result:
            raise ValueError('Duplicate JSON key in source spans')
        result[key]=value
    return result


def _exact(value, names):
    if not isinstance(value,dict) or set(value)!=set(names):
        raise ValueError('Unexpected or missing source span fields')


def load_source_spans(path, *, max_spans=10000):
    """Schema 1: explicit video/session scope, ordered first/last endpoints."""
    if type(max_spans) is not int or max_spans<1:
        raise ValueError('Expected positive max_spans')
    with Path(path).open('rb') as f:
        raw=f.read(MAX_SOURCE_BYTES+1)
    if len(raw)>MAX_SOURCE_BYTES:
        raise ValueError('Source spans exceed 16 MiB')
    data=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
    _exact(data,('schema_version','video_id','tracking_session_id','spans'))
    if type(data['schema_version']) is not int or data['schema_version']!=1:
        raise ValueError('Unsupported source span schema')
    scope=(data['video_id'],data['tracking_session_id'])
    TrackKey(*scope,0)  # validate even an empty source
    if not isinstance(data['spans'],list) or len(data['spans'])>max_spans:
        raise ValueError('Invalid source span list or input limit exceeded')
    spans=[]
    for item in data['spans']:
        _exact(item,('tracker_id','first','last'))
        key=TrackKey(*scope,item['tracker_id'])
        endpoints=[]
        for name in ('first','last'):
            e=item[name]
            _exact(e,('frame_index','timestamp','x','y'))
            endpoints.append(TrackEndpoint(key,**e))
        spans.append(TrackSpan(*endpoints))
    return scope,tuple(spans)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    export=sub.add_parser('export')
    export.add_argument('--reference',required=True)
    export.add_argument('--source-spans',required=True)
    export.add_argument('--experiment-id',required=True)
    export.add_argument('--split',choices=('development','validation','test'),required=True)
    export.add_argument('--max-gap',type=float,required=True)
    export.add_argument('--max-distance',type=float,required=True)
    export.add_argument('--max-input-spans',type=int,default=10000)
    export.add_argument('--max-pair-checks',type=int,default=100000)
    export.add_argument('--max-candidates',type=int,default=1000)
    export.add_argument('--max-total-pair-checks',type=int,default=1_000_000)
    export.add_argument('--top-k',type=int,action='append')
    export.add_argument('--comparison-gap',type=float,action='append')
    export.add_argument('--comparison-distance',type=float,action='append')
    export.add_argument('--include-diagnostics',action='store_true')
    export.add_argument('--output',required=True)
    verify=sub.add_parser('verify')
    verify.add_argument('--directory',required=True)
    for command in (export,verify):
        command.add_argument('--max-total-bytes',type=int,default=64*1024*1024)
    args=parser.parse_args(argv)
    try:
        if args.command=='verify':
            manifest=verify_evaluation_export(args.directory,max_total_bytes=args.max_total_bytes)
        else:
            if (args.comparison_gap is None)!=(args.comparison_distance is None):
                raise ValueError('Comparison requires both gaps and distances')
            if args.split=='test' and args.comparison_gap is not None:
                raise ValueError('Policy comparison is not permitted on the test split')
            scope,spans=load_source_spans(args.source_spans,max_spans=args.max_input_spans)
            dataset=load_reference_dataset(args.reference)
            if scope!=(dataset.reference.video_id,dataset.reference.tracking_session_id):
                raise ValueError('Source scope must match reference scope')
            budgets=dict(max_input_spans=args.max_input_spans,max_pair_checks=args.max_pair_checks,
                         max_candidates=args.max_candidates)
            policy=CandidatePolicy(args.max_gap,args.max_distance,**budgets)
            batch=generate_continuity_candidates(spans,policy)
            comparisons=(build_candidate_policy_grid(tuple(args.comparison_gap),
                         tuple(args.comparison_distance),**budgets)
                         if args.comparison_gap is not None else None)
            report=build_research_evaluation_report(args.experiment_id,batch,dataset,
                        spans=spans,scope=scope,split=args.split,
                        top_ks=tuple(args.top_k) if args.top_k is not None else (1,5,10),
                        comparison_policies=comparisons,max_total_pair_checks=args.max_total_pair_checks)
            manifest=export_evaluation_report(report,args.output,
                        include_diagnostics=args.include_diagnostics,max_total_bytes=args.max_total_bytes)
        print(json.dumps(asdict(manifest),indent=2,allow_nan=False))
        return 0
    except (ValueError,OSError,TypeError,OverflowError) as exc:
        print(f'Error: {exc}',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
