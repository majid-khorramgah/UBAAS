"""Strict phase 13 acceptance; missing files, skips and native errors fail."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
REQUIRED=(
 'test_annotation_selection.py','test_annotation_selection_service.py','test_annotation_selection_view.py',
 'test_manual_event_editing.py','test_timeline_operations.py','test_batch_annotation.py',
 'test_event_metadata.py','test_manual_review.py','test_manual_history.py',
 'test_manual_annotation_integration.py','test_manual_annotation_acceptance.py',
 'test_behaviour_annotation_integration.py','test_behaviour_revision_service.py','test_behaviour_validation.py',
 'test_ethogram.py','test_ethogram_service.py')


def assess(xml, log, returncode, required=REQUIRED):
    counts=dict(tests=0,failures=0,errors=0,skipped=0)
    seen=set(); valid=False
    try:
        root=ET.parse(xml).getroot()
        suites=[root] if root.tag=='testsuite' else root.findall('testsuite') if root.tag=='testsuites' else []
        cases=[c for s in suites for c in s.findall('testcase')]
        counts['tests']=len(cases)
        for c in cases:
            seen.add(c.get('classname','').split('.')[-1]+'.py')
            for k,tag in [('failures','failure'),('errors','error'),('skipped','skipped')]:
                counts[k]+=int(c.find(tag) is not None)
        valid=bool(cases) and all(sum(int(s.attrib[k]) for s in suites)==v for k,v in counts.items())
    except (OSError,ET.ParseError,KeyError,ValueError):
        pass
    missing=sorted(set(required)-seen)
    native=any(x in log.lower() for x in ('windows fatal exception','fatal python error','segmentation fault'))
    passed=valid and returncode==0 and not missing and not native and not any(counts[k] for k in ('failures','errors','skipped'))
    return dict(software_acceptance='passed' if passed else 'failed',research_validation='not_assessed',
        returncode=returncode,junit_valid=valid,native_diagnostic=native,missing_test_modules=missing,**counts)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    out=p.parse_args().output.resolve();out.mkdir(parents=True,exist_ok=False)
    missing=[f for f in REQUIRED if not (ROOT/'tests'/f).is_file()]
    xml=out/'junit.xml'
    if missing:
        log='Missing required files: '+', '.join(missing);code=1
    else:
        result=subprocess.run([sys.executable,'-m','pytest',*[f'tests/{f}' for f in REQUIRED],'-q','-rs', '--junitxml',str(xml)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=result.stdout.decode('utf-8',errors='replace');code=result.returncode
    (out/'pytest.log').write_text(log,encoding='utf-8')
    report=assess(xml,log,code);report['missing_files']=missing
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(log);print(json.dumps(report,indent=2))
    return 0 if report['software_acceptance']=='passed' else 1

if __name__=='__main__':raise SystemExit(main())
