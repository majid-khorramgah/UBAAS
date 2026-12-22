"""Research report integration, deterministic exports, integrity and CLI tests."""
from dataclasses import asdict, replace, FrozenInstanceError
from hashlib import sha256
import csv
import json
from pathlib import Path

import pytest

from src.reid import (
    CandidatePolicy, ContinuityPair, EvaluationReference, ReferenceDataset,
    ReferenceLabel, ReferencePair, TrackEndpoint, TrackKey, TrackSpan,
    PolicyEvaluationCase, build_research_evaluation_report,
    evaluate_candidate_policies, export_evaluation_report, verify_evaluation_export,
    generate_continuity_candidates, calculate_evaluation_metrics, evaluate_candidates,
    EVALUATION_REPORT_PROTOCOL, EXPORT_PROTOCOL,
)
from scripts.export_reid_evaluation import main, load_source_spans

P,N,U=ReferenceLabel.POSITIVE,ReferenceLabel.NEGATIVE,ReferenceLabel.UNCERTAIN
ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/'docs/examples/reid_reference_dataset.example.json'
SOURCE=ROOT/'docs/examples/reid_source_spans.example.json'


def fixture(video=1,session='s',labels=None):
    if labels is None:
        labels=((0,1,P),(1,2,N),(0,2,P),(2,3,U),(3,0,N))
    spans=[]
    for i,x in enumerate((0,5,15,20)):
        e=TrackEndpoint(TrackKey(video,session,i),i,i,x,0)
        spans.append(TrackSpan(e,e))
    ref=EvaluationReference(f'ref-{video}',video,session,tuple(
        ReferencePair(ContinuityPair(TrackKey(video,session,a),TrackKey(video,session,b)),l)
        for a,b,l in labels))
    dataset=ReferenceDataset(ref,'Independent synthetic fixture','v1',sha256(str(video).encode()).hexdigest())
    return (video,session),tuple(spans),dataset


def build(*,with_policy=False,split='development',labels=None,**kw):
    scope,spans,dataset=fixture(labels=labels)
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20,max_candidates=2))
    kwargs=dict(spans=spans,scope=scope,split=split,top_ks=(1,2,5))
    if with_policy:
        kwargs['comparison_policies']=(CandidatePolicy(1,5,max_candidates=2),
                                       CandidatePolicy(2,20,max_candidates=2))
    kwargs.update(kw)
    return build_research_evaluation_report('experiment-1',batch,dataset,**kwargs)


def read_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_report_matches_existing_evaluators():
    scope,spans,dataset=fixture()
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20,max_candidates=2))
    r=build()
    assert r.protocol==EVALUATION_REPORT_PROTOCOL
    assert r.errors.counts==evaluate_candidates(batch,dataset.reference)
    assert r.metrics==calculate_evaluation_metrics(r.errors.counts)
    assert r.reference_sha256==dataset.sha256
    assert r.reference_version==dataset.version
    assert r.ranking.retained_count==r.errors.retained_count==2
    assert r.policy_comparison is None


def test_comparison_same_scope_data_and_cutoffs():
    r=build(with_policy=True)
    p=r.policy_comparison
    assert len(p.trials)==2
    assert p.cases[0].spans_sha256==r.errors.spans_sha256
    assert p.cases[0].reference_sha256==r.reference_sha256
    assert p.top_ks==(1,2,5)
    assert p.trials[1].pooled_counts==r.errors.counts


def test_test_split_read_only_but_not_comparison():
    assert build(split='test').split=='test'
    with pytest.raises(ValueError,match='test split'):
        build(with_policy=True,split='test')


@pytest.mark.parametrize('bad',['','holdout',None,False,'Test'])
def test_reject_invalid_split(bad):
    with pytest.raises(ValueError,match='split'):
        build(split=bad)


@pytest.mark.parametrize('bad',[0,True,None,1.1])
def test_bad_comparison_budget(bad):
    with pytest.raises(ValueError,match='budget'):
        build(max_total_pair_checks=bad)


@pytest.mark.parametrize('bad',['',' ',None,1,'x'*129])
def test_bad_experiment_id(bad):
    scope,spans,dataset=fixture()
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='experiment ID'):
        build_research_evaluation_report(bad,batch,dataset,spans=spans,scope=scope,split='development')


@pytest.mark.parametrize('update', [{'version':''},{'annotation_source':' '},{'sha256':'bad'},{'reference':None}])
def test_bad_dataset_metadata(update):
    scope,spans,dataset=fixture()
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='dataset'):
        build_research_evaluation_report('x',batch,replace(dataset,**update),
                                          spans=spans,scope=scope,split='development')


def test_missing_spans_supported_only_in_single_case_diagnostics():
    r=build(labels=((0,8,P),))
    assert r.errors.counts.false_negative==1
    with pytest.raises(ValueError,match='missing'):
        build(with_policy=True,labels=((0,8,P),))


def test_scope_and_replay_not_bypassed():
    with pytest.raises(ValueError,match='scope'):
        build(scope=(2,'s'))
    with pytest.raises(ValueError,match='reproduce'):
        build(spans=fixture()[1][:3])


def test_report_immutable_and_deterministic():
    assert build(with_policy=True)==build(with_policy=True)
    with pytest.raises(FrozenInstanceError):
        build().split='test'


def test_default_summary_export_no_pair_details(tmp_path):
    r=build()
    dest=tmp_path/'summary'
    m=export_evaluation_report(r,dest)
    assert m.protocol==EXPORT_PROTOCOL
    assert verify_evaluation_export(dest)==m
    assert set(x.name for x in dest.iterdir())=={'manifest.json','report.json','summary.csv','ranking.csv','miss_reasons.csv'}
    payload=read_json(dest/'report.json')
    assert payload['schema_version']==1
    assert not payload['include_diagnostics']
    assert 'diagnostics' not in payload['report']['errors']
    summary=read_csv(dest/'summary.csv')[0]
    assert int(summary['true_positive'])==r.errors.counts.true_positive
    assert int(summary['retained_count'])==2
    assert summary['reference_sha256']==r.reference_sha256
    assert [int(x['k']) for x in read_csv(dest/'ranking.csv')]==[1,2,5]
    assert read_csv(dest/'ranking.csv')[-1]['shortfall']=='3'
    assert len(read_csv(dest/'miss_reasons.csv'))==8


def test_full_export_includes_pair_rows_and_policy_tables(tmp_path):
    r=build(with_policy=True)
    dest=tmp_path/'full'
    m=export_evaluation_report(r,dest,include_diagnostics=True)
    assert verify_evaluation_export(dest)==m
    assert m.include_diagnostics and m.has_policy_comparison
    assert len(m.files)==9
    rows=read_csv(dest/'diagnostics.csv')
    assert len(rows)==len(r.errors.diagnostics)
    assert int(rows[0]['rank'])==1
    assert rows[0]['candidate_id']==r.errors.diagnostics[0].candidate_id
    assert rows[-1]['rank']==''
    assert len(read_csv(dest/'policy_trials.csv'))==2
    assert len(read_csv(dest/'policy_cases.csv'))==2
    assert len(read_csv(dest/'policy_ranking.csv'))==6
    assert len(read_json(dest/'report.json')['report']['errors']['diagnostics'])==len(rows)


def test_standalone_multi_video_policy_export(tmp_path):
    a,b=fixture(1),fixture(2)
    cases=tuple(PolicyEvaluationCase(scope,'validation',d,spans) for scope,spans,d in (a,b))
    p=evaluate_candidate_policies(cases,(CandidatePolicy(1,5),CandidatePolicy(2,20)))
    dest=tmp_path/'policy'
    m=export_evaluation_report(p,dest)
    assert m.report_kind=='policy_grid' and m.has_policy_comparison and not m.include_diagnostics
    assert verify_evaluation_export(dest)==m
    assert len(read_csv(dest/'policy_sources.csv'))==2
    assert len(read_csv(dest/'policy_cases.csv'))==4
    assert len(read_csv(dest/'policy_ranking.csv'))==12
    assert not (dest/'summary.csv').exists()
    with pytest.raises(ValueError):
        export_evaluation_report(p,tmp_path/'bad',include_diagnostics=True)


def test_export_bytes_reproducible(tmp_path):
    r=build(with_policy=True)
    a,b=tmp_path/'a',tmp_path/'b'
    assert export_evaluation_report(r,a,include_diagnostics=True)==export_evaluation_report(r,b,include_diagnostics=True)
    assert all(p.read_bytes()==(b/p.name).read_bytes() for p in a.iterdir())


def test_null_ratio_csv_blank_json_null(tmp_path):
    r=build(labels=())
    dest=tmp_path/'undefined'
    export_evaluation_report(r,dest)
    assert read_csv(dest/'summary.csv')[0]['precision']==''
    assert read_json(dest/'report.json')['report']['metrics']['precision'] is None
    assert read_csv(dest/'summary.csv')[0]['true_positive']=='0'


@pytest.mark.parametrize('danger',['=1+1',' +SUM(1)','-1+1','@SUM(1)','\t=1','\n=1','\r=1'])
def test_csv_text_formula_protection(tmp_path,danger):
    r=replace(build(),experiment_id=danger)
    dest=tmp_path/'safe'
    export_evaluation_report(r,dest,include_diagnostics=True)
    assert read_csv(dest/'summary.csv')[0]['experiment_id']=="'"+danger
    assert read_json(dest/'report.json')['report']['experiment_id']==danger
    rows=read_csv(dest/'diagnostics.csv')
    reverse=next(x for x in rows if x['previous_tracker_id']=='3' and x['following_tracker_id']=='0')
    assert reverse['gap_seconds']=='-3'


def test_unicode_and_quoted_csv_text(tmp_path):
    r=replace(build(),annotation_source='پژوهشگر, "مستقل"')
    dest=tmp_path/'unicode'
    export_evaluation_report(r,dest)
    assert read_csv(dest/'summary.csv')[0]['annotation_source']==r.annotation_source
    assert read_json(dest/'report.json')['report']['annotation_source']==r.annotation_source


def test_existing_output_never_overwritten(tmp_path):
    dest=tmp_path/'exists'
    dest.mkdir()
    (dest/'report.json').write_bytes(b'original')
    with pytest.raises(FileExistsError):
        export_evaluation_report(build(),dest)
    assert (dest/'report.json').read_bytes()==b'original'
    assert len(list(dest.iterdir()))==1


def test_existing_file_and_missing_parent(tmp_path):
    path=tmp_path/'existing'
    path.write_text('original')
    with pytest.raises(FileExistsError):
        export_evaluation_report(build(),path)
    with pytest.raises(ValueError,match='parent'):
        export_evaluation_report(build(),tmp_path/'missing'/'child')
    assert not (tmp_path/'missing').exists()


def test_serialized_budget_exact_and_fail_before_writing(tmp_path):
    r=build()
    a=tmp_path/'a'
    export_evaluation_report(r,a)
    total=sum(p.stat().st_size for p in a.iterdir())
    b=tmp_path/'b'
    assert export_evaluation_report(r,b,max_total_bytes=total)==verify_evaluation_export(b,max_total_bytes=total)
    c=tmp_path/'c'
    with pytest.raises(ValueError,match='budget'):
        export_evaluation_report(r,c,max_total_bytes=total-1)
    assert not c.exists()
    with pytest.raises(ValueError,match='budget'):
        verify_evaluation_export(a,max_total_bytes=total-1)


@pytest.mark.parametrize('bad',[0,-1,True,None,1.0,128*1024*1024+1])
def test_invalid_export_budget(tmp_path,bad):
    with pytest.raises(ValueError,match='budget'):
        export_evaluation_report(build(),tmp_path/'bad',max_total_bytes=bad)
    with pytest.raises(ValueError,match='budget'):
        verify_evaluation_export(tmp_path,max_total_bytes=bad)


def test_reject_invalid_include_and_report(tmp_path):
    with pytest.raises(ValueError,match='boolean'):
        export_evaluation_report(build(),tmp_path/'a',include_diagnostics=1)
    with pytest.raises(ValueError,match='Expected'):
        export_evaluation_report({},tmp_path/'b')
    with pytest.raises(ValueError,match='Inconsistent'):
        export_evaluation_report(replace(build(),protocol='bad'),tmp_path/'c')
    assert not list(tmp_path.iterdir())


def test_inconsistent_report_metrics_and_policy_rejected(tmp_path):
    r=build(with_policy=True)
    with pytest.raises(ValueError,match='Inconsistent'):
        export_evaluation_report(replace(r,metrics=replace(r.metrics,recall=.99)),tmp_path/'m')
    with pytest.raises(ValueError,match='Inconsistent'):
        export_evaluation_report(replace(r,split='test'),tmp_path/'t')
    bad=replace(r.policy_comparison,cases=(replace(r.policy_comparison.cases[0],spans_sha256='0'*64),))
    with pytest.raises(ValueError,match='Inconsistent'):
        export_evaluation_report(replace(r,policy_comparison=bad),tmp_path/'p')


def test_nonfinite_export_rejected(tmp_path):
    r=build()
    # Forged in-memory ranking is not a supported input, but JSON must fail closed.
    at_k=(replace(r.ranking.at_k[0],judged_precision=float('nan')),)+r.ranking.at_k[1:]
    bad=replace(r,ranking=replace(r.ranking,at_k=at_k))
    with pytest.raises(ValueError):
        export_evaluation_report(bad,tmp_path/'bad')
    assert not (tmp_path/'bad').exists()


def test_write_failure_cleans_own_outputs(tmp_path,monkeypatch):
    dest=tmp_path/'interrupted'
    original=Path.open
    def failing(self,*args,**kwargs):
        if self.name=='report.json' and self.parent==dest:
            raise OSError('synthetic disk failure')
        return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,'open',failing)
    with pytest.raises(OSError,match='disk failure'):
        export_evaluation_report(build(),dest)
    assert not dest.exists()


@pytest.mark.parametrize('tamper',['changed_same_length','truncated','missing','extra','no_manifest','path_traversal',
                                  'duplicate','schema_bool','wrong_flag','wrong_hash','negative_size','duplicate_json_key'])
def test_integrity_verification_rejects_tampering(tmp_path,tamper):
    dest=tmp_path/'export'
    export_evaluation_report(build(),dest)
    p=dest/'summary.csv'
    manifest=dest/'manifest.json'
    data=read_json(manifest)
    if tamper=='changed_same_length':
        content=p.read_bytes()
        p.write_bytes(content[:-2]+b'X'+content[-1:])
    elif tamper=='truncated':
        p.write_bytes(p.read_bytes()[:-1])
    elif tamper=='missing':
        p.unlink()
    elif tamper=='extra':
        (dest/'unexpected.csv').write_text('x')
    elif tamper=='no_manifest':
        manifest.unlink()
    elif tamper=='duplicate_json_key':
        manifest.write_text('{"schema_version":1,"schema_version":1}')
    else:
        if tamper=='path_traversal':
            data['files'][0]['name']='../outside'
        elif tamper=='duplicate':
            data['files'][0]=data['files'][1]
        elif tamper=='schema_bool':
            data['schema_version']=True
        elif tamper=='wrong_flag':
            data['include_diagnostics']=True
        elif tamper=='wrong_hash':
            data['files'][0]['sha256']='0'*64
        else:
            data['files'][0]['size_bytes']=-1
        manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        verify_evaluation_export(dest)


def test_symlinks_not_accepted(tmp_path):
    dest=tmp_path/'export'
    export_evaluation_report(build(),dest)
    p=dest/'report.json'
    target=tmp_path/'outside.json'
    p.rename(target)
    try:
        p.symlink_to(target)
    except (OSError,NotImplementedError):
        # No skip added: verify regular file missing when OS disallows symlinks.
        assert not p.exists()
    with pytest.raises(ValueError):
        verify_evaluation_export(dest)


def test_source_span_loader_empty_valid_and_example(tmp_path):
    scope,spans=load_source_spans(SOURCE)
    assert scope==(1,'s') and len(spans)==4
    path=tmp_path/'empty.json'
    path.write_text(json.dumps({'schema_version':1,'video_id':1,'tracking_session_id':'s','spans':[]}))
    assert load_source_spans(path)==((1,'s'),())


@pytest.mark.parametrize('kind',['schema','scope','unknown','duplicate','bad_date','negative_coordinate','wrong_endpoint','missing','limit'])
def test_strict_source_loader(tmp_path,kind):
    data=read_json(SOURCE)
    p=tmp_path/'invalid.json'
    if kind=='duplicate':
        p.write_text('{"schema_version":1,"schema_version":1}')
    else:
        if kind=='schema':
            data['schema_version']=True
        elif kind=='scope':
            data['video_id']=False
        elif kind=='unknown':
            data['unexpected']=1
        elif kind=='bad_date':
            data['spans'][0]['first']['timestamp']=float('nan')
        elif kind=='negative_coordinate':
            data['spans'][0]['first']['x']=-1
        elif kind=='wrong_endpoint':
            data['spans'][0]['last']['x']=1
        elif kind=='missing':
            data['spans'][0].pop('last')
        p.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_source_spans(p,max_spans=1 if kind=='limit' else 10000)


def cli_args(dest,split='development'):
    return ['export','--reference',str(REFERENCE),'--source-spans',str(SOURCE),
            '--experiment-id','synthetic','--split',split,'--max-gap','2','--max-distance','20','--output',str(dest)]


def test_cli_export_and_verify(tmp_path,capsys):
    dest=tmp_path/'cli'
    assert main(cli_args(dest)+['--include-diagnostics','--comparison-gap','1','--comparison-distance','5'])==0
    assert main(['verify','--directory',str(dest)])==0
    assert verify_evaluation_export(dest).include_diagnostics
    assert 'sha256' in capsys.readouterr().out


def test_cli_test_comparison_and_incomplete_grid_rejected(tmp_path):
    a,b=tmp_path/'a',tmp_path/'b'
    assert main(cli_args(a,'test')+['--comparison-gap','1','--comparison-distance','5'])==1
    assert main(cli_args(b)+['--comparison-gap','1'])==1
    assert not a.exists() and not b.exists()


def test_cli_verify_corrupt_export(tmp_path):
    dest=tmp_path/'bad'
    assert main(cli_args(dest))==0
    (dest/'report.json').unlink()
    assert main(['verify','--directory',str(dest)])==1
