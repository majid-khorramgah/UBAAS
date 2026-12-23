"""Run the explicit chapter 16 suite and preserve acceptance evidence."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

SUITES = ('manifest','extraction','preparation','splitting','leakage','distribution','versioning','integration')


def verify(output):
    root = Path(__file__).resolve().parents[1]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    files = [f'tests/test_dataset_{name}.py' for name in SUITES]
    missing = [name for name in files if not (root/name).is_file()]
    report = {'passed':False,'missing':missing,'research_validation':'not_assessed','eligible_for_training':False}
    if not missing:
        xml = output/'results.xml'
        command = [sys.executable,'-m','pytest',*files,'-q','-rs','-W','error::FutureWarning',f'--junitxml={xml}']
        run = subprocess.run(command,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (output/'pytest.log').write_bytes(run.stdout)
        report['returncode']=run.returncode
        try:
            tree=ET.parse(xml)
            cases=list(tree.iter('testcase'))
            counts={key:sum(case.find(key) is not None for case in cases) for key in ('failure','error','skipped')}
            report.update(tests=len(cases),**counts)
            covered=all(any(case.get('classname','').split('.')[-1]==f'test_dataset_{name}' for case in cases) for name in SUITES)
            report['all_suites_present']=covered
            report['passed']=run.returncode==0 and bool(cases) and covered and not any(counts.values())
        except (OSError,ET.ParseError) as exc:
            report['xml_error']=str(exc)
    (output/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    report=verify(args.output)
    print(json.dumps(report,indent=2))
    return 0 if report['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
