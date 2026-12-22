"""Audit pytest JUnit evidence for Phase 9 engineering acceptance.

This is a consistency/checklist verifier, not a test runner, signature,
checkpoint authenticator, dataset benchmark or certification of completeness.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

MAX_XML_BYTES = 16 * 1024 * 1024
# Phase 9.9.8 collection (2167) + the three mandatory workflow tests.
MIN_COLLECTION = 2170
WORKFLOWS = frozenset(
    'test_reid_phase_acceptance::' + name for name in (
        'test_native_export_to_appearance_matching',
        'test_native_appearance_and_persisted_review_workflow',
        'test_capped_queue_and_held_out_reference_acceptance',
    )
)
YOLO = 'Set UBAAS_YOLO_WEIGHTS for genuine checkpoint inference.'
OPTIONAL_CHECKPOINTS = {
    'test_botsort_tracker::test_real_yolo_and_real_botsort':
        'Set UBAAS_YOLO_WEIGHTS for genuine YOLO/BoT-SORT integration.',
    'test_bytetrack_tracker::test_real_yolo_and_real_bytetrack':
        'Set UBAAS_YOLO_WEIGHTS for genuine YOLO/ByteTrack integration.',
    'test_detection_persistence_service::test_real_checkpoint_single_frame_persistence': YOLO,
    'test_tracking_service::test_real_yolo_detection_to_tracking_service': YOLO,
    'test_video_detection_pipeline::test_real_yolo_sampled_video_to_database': YOLO,
    'test_yolo_integration::test_real_checkpoint_image':
        'Set UBAAS_YOLO_WEIGHTS to opt in to real checkpoint inference.',
    'test_yolo_integration::test_real_checkpoint_video':
        'Set UBAAS_YOLO_WEIGHTS to opt in to real checkpoint inference.',
    'test_reid_osnet_export::test_pretrained_osnet_opt_in':
        'Set both UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256 to verify a trusted pretrained checkpoint',
}


def audit_acceptance(path: str | Path) -> dict:
    """Audit one full pytest JUnit suite; reject unexpected skip/failure evidence."""
    with Path(path).open('rb') as stream:
        data = stream.read(MAX_XML_BYTES+1)
    if len(data) > MAX_XML_BYTES:
        raise ValueError('JUnit XML exceeds byte budget')
    # pytest emits UTF-8. Decode strictly before rejecting DTD/entity declarations
    # (including null-byte encodings), and parse only the bounded local report.
    try:
        xml = data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('JUnit evidence must be UTF-8') from exc
    if '\x00' in xml or '<!DOCTYPE' in xml.upper() or '<!ENTITY' in xml.upper():
        raise ValueError('DTD, entity declarations and NUL bytes are not accepted')
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError('Invalid JUnit XML') from exc
    if root.tag == 'testsuite':
        suite = root
    elif root.tag == 'testsuites' and len(root) == 1 and root[0].tag == 'testsuite':
        suite = root[0]
    else:
        raise ValueError('Expected a single pytest testsuite')
    cases = suite.findall('testcase')
    if len(list(suite.iter('testcase'))) != len(cases) or suite.findall('testsuite'):
        raise ValueError('Nested test suites are not accepted')

    counts = dict(tests=len(cases), passed=0, failures=0, errors=0, skipped=0)
    outcomes = {}
    unexpected_skips, unsuccessful = [], []
    for case in cases:
        module = case.get('classname', '').rsplit('.', 1)[-1]
        name = case.get('name', '')
        if not module or not name:
            raise ValueError('Missing testcase identity')
        node = module + '::' + name
        if node in outcomes:
            raise ValueError('Duplicate testcase identity: ' + node)
        marks = [child for child in case if child.tag in ('failure', 'error', 'skipped')]
        if len(marks) > 1:
            raise ValueError('Ambiguous testcase outcome: ' + node)
        if not marks:
            counts['passed'] += 1
            outcomes[node] = 'passed'
        elif marks[0].tag == 'skipped':
            counts['skipped'] += 1
            outcomes[node] = 'skipped'
            if node not in OPTIONAL_CHECKPOINTS or marks[0].get('message') != OPTIONAL_CHECKPOINTS[node]:
                unexpected_skips.append(node)
        else:
            counts['failures' if marks[0].tag == 'failure' else 'errors'] += 1
            outcomes[node] = marks[0].tag
            unsuccessful.append(node)

    for key in ('tests', 'failures', 'errors', 'skipped'):
        if suite.get(key) != str(counts[key]):
            raise ValueError('JUnit counter mismatch: ' + key)
    missing = sorted((WORKFLOWS | OPTIONAL_CHECKPOINTS.keys()) - outcomes.keys())
    nonpassing_workflows = sorted(node for node in WORKFLOWS
                                  if outcomes.get(node) not in (None, 'passed'))
    pending = sorted(node for node in OPTIONAL_CHECKPOINTS if outcomes.get(node) == 'skipped'
                     and node not in unexpected_skips)
    checkpoints_passed = sorted(node for node in OPTIONAL_CHECKPOINTS if outcomes.get(node) == 'passed')
    software_accepted = (counts['tests'] >= MIN_COLLECTION and not missing and not unsuccessful
                         and not unexpected_skips and not nonpassing_workflows)
    return {
        'schema_version': 1,
        'junit_sha256': sha256(data).hexdigest(),
        'minimum_collection': MIN_COLLECTION,
        'counts': counts,
        'software_acceptance': 'passed' if software_accepted else 'not_passed',
        'checkpoint_verification': ('passed' if len(checkpoints_passed) == len(OPTIONAL_CHECKPOINTS)
                                    else 'pending' if len(checkpoints_passed)+len(pending) == len(OPTIONAL_CHECKPOINTS)
                                    else 'not_passed'),
        'research_validation': 'not_assessed',
        'pending_checkpoints': [{'test': node, 'reason': OPTIONAL_CHECKPOINTS[node]} for node in pending],
        'passed_checkpoints': checkpoints_passed,
        'missing_required_tests': missing,
        'unexpected_skips': sorted(unexpected_skips),
        'failed_or_errored': sorted(unsuccessful),
        'nonpassing_workflow_tests': nonpassing_workflows,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--junit', required=True, type=Path)
    parser.add_argument('--require-checkpoints', action='store_true',
                        help='Also require every opt-in real-checkpoint test to pass')
    args = parser.parse_args(argv)
    try:
        report = audit_acceptance(args.junit)
    except (OSError, ValueError) as exc:
        print(f'Cannot audit JUnit evidence: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    accepted = report['software_acceptance'] == 'passed'
    if args.require_checkpoints:
        accepted = accepted and report['checkpoint_verification'] == 'passed'
    return 0 if accepted else 1


if __name__ == '__main__':
    raise SystemExit(main())
