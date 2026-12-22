"""Versioned, deterministic research reports and local JSON/CSV exports."""
from dataclasses import asdict, dataclass, fields
from enum import Enum
from hashlib import sha256
import csv
import io
import json
from pathlib import Path
import re

from .candidate_batch import CandidateBatch, CandidatePolicy, TrackSpan
from .error_analysis import ERROR_ANALYSIS_PROTOCOL, ErrorAnalysisReport, analyze_candidate_errors
from .evaluation import EvaluationCounts, EvaluationReference
from .evaluation_metrics import EvaluationMetrics, calculate_evaluation_metrics
from .policy_evaluation import (POLICY_EVALUATION_PROTOCOL, PolicyEvaluationCase,
                                PolicyEvaluationReport, evaluate_candidate_policies)
from .ranking_evaluation import (RANKING_EVALUATION_PROTOCOL, CandidateRankingEvaluation,
                                 RankingAtK, evaluate_candidate_ranking)
from .reference_dataset import ReferenceDataset

EVALUATION_REPORT_PROTOCOL = 'ubaas-local-continuity-research-report-v1'
EXPORT_PROTOCOL = 'ubaas-reid-evaluation-export-v1'
MAX_EXPORT_BYTES = 128 * 1024 * 1024
DEFAULT_EXPORT_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024


@dataclass(frozen=True)
class PersistedEvaluationProvenance:
    """Database source identity; not a signature of original observations."""
    batch_id: int
    tracking_run_id: int
    detection_run_id: int
    project_id: int
    video_id: int
    tracking_session_id: str
    first_frame: int
    last_frame: int
    frame_step: int
    batch_fingerprint: str

    def __post_init__(self):
        ids = (self.batch_id, self.tracking_run_id, self.detection_run_id,
               self.project_id, self.video_id, self.frame_step)
        if (any(type(v) is not int or v < 1 for v in ids)
                or type(self.first_frame) is not int or type(self.last_frame) is not int
                or not 0 <= self.first_frame <= self.last_frame
                or (self.last_frame - self.first_frame) % self.frame_step
                or not _nonblank(self.tracking_session_id)
                or not _digest_ok(self.batch_fingerprint)):
            raise ValueError('Invalid persisted evaluation provenance')

    @property
    def scope(self) -> tuple[int, str]:
        return self.video_id, self.tracking_session_id


@dataclass(frozen=True)
class ResearchEvaluationReport:
    experiment_id: str
    split: str
    reference_version: str
    annotation_source: str
    reference_sha256: str
    metrics: EvaluationMetrics
    ranking: CandidateRankingEvaluation
    errors: ErrorAnalysisReport
    policy_comparison: PolicyEvaluationReport | None
    protocol: str = EVALUATION_REPORT_PROTOCOL
    persisted_source: PersistedEvaluationProvenance | None = None


@dataclass(frozen=True)
class ExportFile:
    name: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class ExportManifest:
    report_kind: str
    include_diagnostics: bool
    has_policy_comparison: bool
    files: tuple[ExportFile, ...]
    schema_version: int = 1
    protocol: str = EXPORT_PROTOCOL


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _digest_ok(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def build_research_evaluation_report(
    experiment_id: str,
    batch: CandidateBatch,
    dataset: ReferenceDataset,
    *,
    spans: tuple[TrackSpan, ...],
    scope: tuple[int, str],
    split: str,
    top_ks: tuple[int, ...] = (1, 5, 10),
    comparison_policies: tuple[CandidatePolicy, ...] | None = None,
    max_total_pair_checks: int = 1_000_000,
) -> ResearchEvaluationReport:
    """Compute consistent metrics, ranking and errors from one source queue.

    Optional comparisons regenerate policies from the same spans/reference
    on development/validation only. Test data can be evaluated read-only,
    but never used for policy comparison through this API. Split declarations
    and source/dataset authenticity are the caller's responsibility.
    """
    if not _nonblank(experiment_id) or len(experiment_id) > 128:
        raise ValueError('Expected experiment ID of 1..128 characters')
    if not isinstance(split, str) or split not in ('development', 'validation', 'test'):
        raise ValueError('Expected development, validation or test split')
    if (not isinstance(dataset, ReferenceDataset)
            or not isinstance(dataset.reference, EvaluationReference)
            or not _nonblank(dataset.version) or not _nonblank(dataset.annotation_source)
            or not _digest_ok(dataset.sha256)):
        raise ValueError('Expected versioned reference dataset with SHA-256')
    if type(max_total_pair_checks) is not int or max_total_pair_checks < 1:
        raise ValueError('Invalid total pair-check budget')
    if comparison_policies is not None and split == 'test':
        raise ValueError('Policy comparison is not permitted on the test split')

    errors = analyze_candidate_errors(batch, dataset.reference, spans=spans, scope=scope)
    ranking = evaluate_candidate_ranking(batch, dataset.reference, top_ks=top_ks, scope=scope)
    comparison = None
    if comparison_policies is not None:
        case = PolicyEvaluationCase(scope, split, dataset, spans)
        comparison = evaluate_candidate_policies(
            (case,), comparison_policies, top_ks=top_ks,
            max_total_pair_checks=max_total_pair_checks)
    return ResearchEvaluationReport(
        experiment_id, split, dataset.version, dataset.annotation_source, dataset.sha256,
        calculate_evaluation_metrics(errors.counts), ranking, errors, comparison)


def _columns(cls):
    return tuple(f.name for f in fields(cls))


def _scope_columns(scope):
    return {'video_id':scope[0], 'tracking_session_id':scope[1]}


def _csv_value(value):
    if isinstance(value, Enum):
        value = value.value
    # Protect text beginning with common spreadsheet formula triggers.
    # Numeric values (including genuine negative measurements) stay numeric.
    if isinstance(value, str) and (
        value.startswith(('\t','\r','\n')) or value.lstrip().startswith(('=','+','-','@'))
    ):
        return "'" + value
    return value


def _csv_bytes(columns, rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k:_csv_value(v) for k,v in row.items()})
    return stream.getvalue().encode('utf-8-sig')


def _json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2,
                       sort_keys=True) + '\n').encode('utf-8')


_COUNTS = _columns(EvaluationCounts)
_METRICS = _columns(EvaluationMetrics)
_POLICY = _columns(CandidatePolicy)
_RANKING = _columns(RankingAtK) + ('shortfall',)
_SCOPE = ('video_id', 'tracking_session_id')
_WORK = ('input_count', 'unique_track_count', 'pair_checks', 'eligible_count',
         'retained_count', 'omitted_candidate_count')
_POLICY_FILES = ('policy_sources.csv','policy_trials.csv','policy_cases.csv','policy_ranking.csv')
_SINGLE_FILES = ('summary.csv','ranking.csv','miss_reasons.csv')
_DIAGNOSTIC_COLUMNS = ('previous_tracker_id','following_tracker_id','reference_label','outcome',
                       'rank','candidate_id','previous_observed','following_observed','frame_gap',
                       'gap_seconds','distance_pixels','distance_overflow','miss_reason',
                       'alternative_successors','alternative_predecessors')


def _rank_row(r):
    return dict(asdict(r), shortfall=r.shortfall)


def _work(errors):
    return {name:getattr(errors,name) for name in _WORK}


def _single_csv(report, include_diagnostics):
    e, r = report.errors, report.ranking
    summary = {
        'experiment_id':report.experiment_id, 'split':report.split,
        'reference_id':e.reference_id, 'reference_version':report.reference_version,
        'annotation_source':report.annotation_source, 'reference_sha256':report.reference_sha256,
        'reference_content_sha256':e.reference_content_sha256, 'spans_sha256':e.spans_sha256,
        **_scope_columns(e.scope), **asdict(e.policy), **_work(e),
        **asdict(e.counts), **asdict(report.metrics),
        'reference_uncertain_count':r.reference_uncertain_count,
        'first_known_positive_rank':r.first_known_positive_rank,
        'uncertain_not_retained':e.uncertain_not_retained,
        'false_positives_with_alternatives':e.false_positives_with_alternatives,
    }
    if report.persisted_source is not None:
        source = asdict(report.persisted_source)
        source.pop('video_id')
        source.pop('tracking_session_id')
        summary.update(source)
    files = {
        'summary.csv':_csv_bytes(tuple(summary), (summary,)),
        'ranking.csv':_csv_bytes(_RANKING, (_rank_row(x) for x in r.at_k)),
        'miss_reasons.csv':_csv_bytes(('reason','count'), (asdict(x) for x in e.missed_positives_by_reason)),
    }
    if include_diagnostics:
        def rows():
            for d in e.diagnostics:
                row = asdict(d)
                row.pop('pair')
                yield {'previous_tracker_id':d.pair.previous.tracker_id,
                       'following_tracker_id':d.pair.following.tracker_id, **row}
        files['diagnostics.csv'] = _csv_bytes(_DIAGNOSTIC_COLUMNS, rows())
    return files


def _policy_csv(report):
    source_columns = _SCOPE + ('reference_id','annotation_source','reference_version',
                               'reference_sha256','spans_sha256','input_count')
    def sources():
        for case in report.cases:
            row = asdict(case)
            yield {**_scope_columns(row.pop('scope')), **row}

    macro_names = ('macro_precision','macro_recall','macro_f1','macro_labelled_coverage')
    macro_columns = tuple(f'{name}_{suffix}' for name in macro_names for suffix in ('mean','defined_cases'))
    work_columns = ('pair_checks','eligible_count','retained_count','omitted_candidate_count')
    trial_columns = ('trial_index',)+_POLICY+work_columns+_COUNTS+_METRICS+macro_columns+(
        'precision_lower_bound','precision_upper_bound')
    case_columns = ('trial_index',)+_SCOPE+_WORK+_COUNTS+_METRICS+('first_known_positive_rank',)

    def trials():
        for index,t in enumerate(report.trials,1):
            yield {'trial_index':index, **asdict(t.policy),
                   **{k:getattr(t,k) for k in work_columns},
                   **asdict(t.pooled_counts), **asdict(t.pooled_metrics),
                   **{f'{name}_{suffix}':getattr(getattr(t,name),suffix)
                      for name in macro_names for suffix in ('mean','defined_cases')},
                   'precision_lower_bound':t.precision_lower_bound,
                   'precision_upper_bound':t.precision_upper_bound}

    def cases():
        for index,t in enumerate(report.trials,1):
            for c in t.cases:
                yield {'trial_index':index, **_scope_columns(c.scope),
                       'input_count':c.input_count,'unique_track_count':c.unique_track_count,
                       'pair_checks':c.pair_checks,'eligible_count':c.ranking.eligible_count,
                       'retained_count':c.ranking.retained_count,
                       'omitted_candidate_count':c.ranking.omitted_candidate_count,
                       **asdict(c.counts), **asdict(c.metrics),
                       'first_known_positive_rank':c.ranking.first_known_positive_rank}

    def rankings():
        for index,t in enumerate(report.trials,1):
            for c in t.cases:
                for row in c.ranking.at_k:
                    yield {'trial_index':index, **_scope_columns(c.scope), **_rank_row(row)}

    return {'policy_sources.csv':_csv_bytes(source_columns,sources()),
            'policy_trials.csv':_csv_bytes(trial_columns,trials()),
            'policy_cases.csv':_csv_bytes(case_columns,cases()),
            'policy_ranking.csv':_csv_bytes(('trial_index',)+_SCOPE+_RANKING,rankings())}


def _validate_single(report):
    e,r = report.errors,report.ranking
    if (report.protocol != EVALUATION_REPORT_PROTOCOL
            or report.split not in ('development','validation','test')
            or not _nonblank(report.experiment_id) or len(report.experiment_id)>128
            or not _digest_ok(report.reference_sha256)
            or not _nonblank(report.reference_version) or not _nonblank(report.annotation_source)
            or not isinstance(e,ErrorAnalysisReport) or e.protocol!=ERROR_ANALYSIS_PROTOCOL
            or not isinstance(r,CandidateRankingEvaluation) or r.protocol!=RANKING_EVALUATION_PROTOCOL
            or e.reference_id!=r.reference_id or e.scope!=(r.video_id,r.tracking_session_id)
            or e.candidate_protocol!=r.candidate_protocol or e.retained_count!=r.retained_count
            or e.eligible_count!=r.eligible_count or e.omitted_candidate_count!=r.omitted_candidate_count
            or report.metrics!=calculate_evaluation_metrics(e.counts)):
        raise ValueError('Inconsistent research evaluation report')
    source = report.persisted_source
    if source is not None and (not isinstance(source, PersistedEvaluationProvenance)
                               or source.scope != e.scope):
        raise ValueError('Inconsistent persisted evaluation source')
    p=report.policy_comparison
    if p is not None:
        if (not isinstance(p,PolicyEvaluationReport) or p.protocol!=POLICY_EVALUATION_PROTOCOL
                or report.split=='test' or p.split!=report.split or len(p.cases)!=1
                or p.cases[0].scope!=e.scope or p.cases[0].reference_id!=e.reference_id
                or p.cases[0].reference_version!=report.reference_version
                or p.cases[0].annotation_source!=report.annotation_source
                or p.cases[0].reference_sha256!=report.reference_sha256
                or p.cases[0].spans_sha256!=e.spans_sha256
                or p.top_ks!=tuple(x.k for x in r.at_k)):
            raise ValueError('Inconsistent policy comparison')


def _validate_budget(max_total_bytes):
    if type(max_total_bytes) is not int or not 1<=max_total_bytes<=MAX_EXPORT_BYTES:
        raise ValueError('Invalid export byte budget')


def _expected_names(kind, include, has_policy):
    if type(include) is not bool or type(has_policy) is not bool:
        raise ValueError('Invalid manifest flags')
    if kind=='single_case':
        names={'report.json',*_SINGLE_FILES}
        if include:
            names.add('diagnostics.csv')
        if has_policy:
            names.update(_POLICY_FILES)
        return names
    if kind=='policy_grid' and not include and has_policy:
        return {'report.json',*_POLICY_FILES}
    raise ValueError('Invalid report kind or flags')


def export_evaluation_report(
    report: ResearchEvaluationReport | PolicyEvaluationReport,
    destination: str | Path,
    *,
    include_diagnostics: bool = False,
    max_total_bytes: int = DEFAULT_EXPORT_BYTES,
) -> ExportManifest:
    """Export into a NEW directory. Manifest is the completion marker.

    Accept reports from the trusted in-process evaluators, not deserialized
    arbitrary objects. Never overwrite existing paths. Summary exports omit
    pair-level diagnostics (including from JSON); explicit opt-in retains them.
    Size budget covers all serialized bytes including the manifest.
    """
    _validate_budget(max_total_bytes)
    if type(include_diagnostics) is not bool:
        raise ValueError('include_diagnostics must be boolean')
    dest=Path(destination)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError('Export destination already exists')
    if not dest.parent.is_dir():
        raise ValueError('Export parent directory must exist')

    if isinstance(report,ResearchEvaluationReport):
        _validate_single(report)
        kind='single_case'
        comparison=report.policy_comparison
        data=asdict(report)
        if report.persisted_source is None:
            # Preserve byte-compatible standalone Phase 9.9.7 exports.
            data.pop('persisted_source')
        if not include_diagnostics:
            data['errors'].pop('diagnostics')
        payloads=_single_csv(report,include_diagnostics)
    elif isinstance(report,PolicyEvaluationReport):
        if (report.protocol!=POLICY_EVALUATION_PROTOCOL or report.split not in ('development','validation')
                or include_diagnostics):
            raise ValueError('Invalid standalone policy report or diagnostics requested')
        kind='policy_grid'
        comparison=report
        data=asdict(report)
        payloads={}
    else:
        raise ValueError('Expected research or policy evaluation report')

    if comparison is not None:
        payloads.update(_policy_csv(comparison))
    payloads['report.json']=_json_bytes({'schema_version':1,'export_protocol':EXPORT_PROTOCOL,
                                       'report_kind':kind,'include_diagnostics':include_diagnostics,
                                       'report':data})
    assert set(payloads)==_expected_names(kind,include_diagnostics,comparison is not None)
    manifest=ExportManifest(kind,include_diagnostics,comparison is not None,tuple(
        ExportFile(name,len(data),sha256(data).hexdigest()) for name,data in sorted(payloads.items())))
    manifest_bytes=_json_bytes(asdict(manifest))
    if (len(manifest_bytes)>MAX_MANIFEST_BYTES
            or len(manifest_bytes)+sum(len(x) for x in payloads.values())>max_total_bytes):
        raise ValueError('Export byte budget exceeded; no files written')

    dest.mkdir(exist_ok=False)
    created=[]
    try:
        # Manifest last: interrupted exports without it are not complete.
        for name,data in [*sorted(payloads.items()),('manifest.json',manifest_bytes)]:
            path=dest/name
            with path.open('xb') as stream:
                created.append(path)
                stream.write(data)
    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        try:
            dest.rmdir()
        except OSError:
            pass
        raise
    return manifest


def _unique_object(items):
    result={}
    for k,v in items:
        if k in result:
            raise ValueError('Duplicate JSON key in manifest')
        result[k]=v
    return result


def verify_evaluation_export(
    directory: str | Path, *, max_total_bytes: int = DEFAULT_EXPORT_BYTES,
) -> ExportManifest:
    """Verify file set, byte lengths and SHA-256; not a signature/authenticity check."""
    _validate_budget(max_total_bytes)
    root=Path(directory)
    path=root/'manifest.json'
    if root.is_symlink() or not root.is_dir() or path.is_symlink() or not path.is_file():
        raise ValueError('Missing regular export manifest')
    with path.open('rb') as f:
        raw=f.read(min(MAX_MANIFEST_BYTES,max_total_bytes)+1)
    if len(raw)>min(MAX_MANIFEST_BYTES,max_total_bytes):
        raise ValueError('Manifest exceeds byte budget')
    manifest=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique_object)
    if (not isinstance(manifest,dict) or set(manifest)!=set(_columns(ExportManifest))
            or type(manifest['schema_version']) is not int or manifest['schema_version']!=1
            or manifest['protocol']!=EXPORT_PROTOCOL or not isinstance(manifest['files'],list)):
        raise ValueError('Invalid export manifest')
    kind,include,has_policy=(manifest['report_kind'],manifest['include_diagnostics'],
                             manifest['has_policy_comparison'])
    expected=_expected_names(kind,include,has_policy)
    entries=manifest['files']
    if len(entries)!=len(expected):
        raise ValueError('Manifest file set mismatch')
    validated={}
    total=len(raw)
    for item in entries:
        if (not isinstance(item,dict) or set(item)!=set(_columns(ExportFile))
                or not isinstance(item['name'],str) or item['name'] not in expected
                or item['name'] in validated or type(item['size_bytes']) is not int
                or item['size_bytes']<0 or not _digest_ok(item['sha256'])):
            raise ValueError('Invalid manifest file entry')
        entry=ExportFile(**item)
        validated[entry.name]=entry
        total+=entry.size_bytes
        if total>max_total_bytes:
            raise ValueError('Export exceeds byte budget')
    if set(validated)!=expected or {p.name for p in root.iterdir()}!=expected|{'manifest.json'}:
        raise ValueError('Actual export file set mismatch')
    for name,entry in validated.items():
        p=root/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=entry.size_bytes:
            raise ValueError(f'Export file size or type mismatch: {name}')
        h=sha256()
        remaining=entry.size_bytes
        with p.open('rb') as f:
            while remaining:
                chunk=f.read(min(remaining,1024*1024))
                if not chunk:
                    raise ValueError(f'Export file truncated: {name}')
                h.update(chunk)
                remaining-=len(chunk)
            if f.read(1) or h.hexdigest()!=entry.sha256:
                raise ValueError(f'Export file digest mismatch: {name}')
    return ExportManifest(kind,include,has_policy,tuple(validated[n] for n in sorted(validated)))
