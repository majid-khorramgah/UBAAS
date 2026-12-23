"""Run trajectory suites in isolated processes and fail closed on native crashes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def run_suite(files, output):
    command = [sys.executable, '-m', 'pytest', *files, '-q', '-rs', '--junitxml', str(output)]
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = result.stdout.decode('utf-8', errors='replace')
    output.with_suffix('.log').write_text(log, encoding='utf-8')
    print(log, end='')
    counts = dict(tests=0, failures=0, errors=0, skipped=0)
    valid = False
    try:
        root = ET.parse(output).getroot()
        suites = [root] if root.tag == 'testsuite' else list(root.findall('testsuite'))
        for suite in suites:
            for k in counts:
                counts[k] += int(suite.attrib[k])
        valid = bool(suites) and counts['tests'] > 0
    except (OSError, ET.ParseError, KeyError, ValueError):
        pass
    native = any(s in log.lower() for s in ('windows fatal exception', 'fatal python error', 'segmentation fault'))
    passed = result.returncode == 0 and valid and not native and not any(counts[k] for k in ('failures','errors','skipped'))
    return dict(files=files, returncode=result.returncode, native_diagnostic=native, junit_valid=valid, **counts, passed=passed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New report directory; never overwritten')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    gui = {'test_trajectory_view.py', 'test_trajectory_point_edit_view.py', 'test_trajectory_integration_view.py'}
    files = sorted(p.name for p in (ROOT/'tests').glob('test_trajectory*.py'))
    required = gui | {'test_trajectory_integration.py', 'test_trajectory_models.py', 'test_trajectory_calibration.py', 'test_trajectory_calibrated_movement_service.py', 'test_trajectory_revision_service.py', 'test_trajectory_point_editing.py', 'test_trajectory_calculations.py', 'test_trajectory_calculation_service.py', 'test_trajectory_endpoints.py', 'test_trajectory_endpoint_service.py', 'test_trajectory_visualisation.py', 'test_trajectory_visualisation_service.py'}
    missing = sorted(required-set(files))
    groups = [[f'tests/{f}' for f in files if f not in gui]] + [[f'tests/{f}'] for f in sorted(gui & set(files))]
    results = [run_suite(group, output/f'suite_{i}.xml') for i,group in enumerate(groups,1) if group]
    passed = not missing and bool(results) and all(r['passed'] for r in results)
    report = dict(schema='ubaas-trajectory-acceptance-v1', software_acceptance='passed' if passed else 'failed', research_validation='not_assessed', missing=missing, suites=results)
    (output/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
