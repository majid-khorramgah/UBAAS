"""Bounded JUnit evidence audit and explicit opt-in checkpoint status."""
import json
from xml.etree import ElementTree as ET

import pytest

from scripts.verify_reid_acceptance import (
    MAX_XML_BYTES, MIN_COLLECTION, OPTIONAL_CHECKPOINTS, WORKFLOWS,
    audit_acceptance, main,
)


def evidence(tmp_path, *, pending=tuple(OPTIONAL_CHECKPOINTS), missing=(),
             unexpected=False, failure=False, duplicate=False, wrong_reason=False,
             too_few=False, wrong_count=False, error=False, wrong_workflow=False):
    suite = ET.Element('testsuite', name='pytest')
    all_nodes = sorted(WORKFLOWS | OPTIONAL_CHECKPOINTS.keys())
    extras = 0 if too_few else MIN_COLLECTION-len(all_nodes)
    all_nodes += [f'test_other::test_{i}' for i in range(extras)]
    for node in all_nodes:
        if node in missing:
            continue
        module, name = node.split('::')
        case = ET.SubElement(suite, 'testcase', classname='tests.'+module, name=name)
        if node in pending:
            ET.SubElement(case, 'skipped', message='wrong' if wrong_reason else OPTIONAL_CHECKPOINTS[node])
        elif node == 'test_other::test_0':
            if unexpected:
                ET.SubElement(case, 'skipped', message='unrelated reason')
            if failure:
                ET.SubElement(case, 'failure')
            if error:
                ET.SubElement(case, 'error')
        elif wrong_workflow and node == sorted(WORKFLOWS)[0]:
            ET.SubElement(case, 'skipped', message='workflow did not run')
    if duplicate:
        ET.SubElement(suite, 'testcase', **suite[0].attrib)
    cases = suite.findall('testcase')
    counts = dict(tests=len(cases), failures=sum(c.find('failure') is not None for c in cases),
                  errors=sum(c.find('error') is not None for c in cases),
                  skipped=sum(c.find('skipped') is not None for c in cases))
    if wrong_count:
        counts['tests'] += 1
    for k, v in counts.items():
        suite.set(k, str(v))
    root = ET.Element('testsuites')
    root.append(suite)
    path = tmp_path/'results.xml'
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)
    return path


@pytest.mark.parametrize('pending', [tuple(OPTIONAL_CHECKPOINTS), tuple(OPTIONAL_CHECKPOINTS)[:1], ()])
def test_acceptance_keeps_checkpoint_status_separate(tmp_path, pending):
    report = audit_acceptance(evidence(tmp_path, pending=pending))
    assert report['counts']['tests'] == MIN_COLLECTION
    assert report['counts']['passed'] == MIN_COLLECTION-len(pending)
    assert report['software_acceptance'] == 'passed'
    assert report['checkpoint_verification'] == ('pending' if pending else 'passed')
    assert report['research_validation'] == 'not_assessed'
    assert {r['test'] for r in report['pending_checkpoints']} == set(pending)


@pytest.mark.parametrize('changes,field', [
    (dict(unexpected=True), 'unexpected_skips'),
    (dict(failure=True), 'failed_or_errored'),
    (dict(error=True), 'failed_or_errored'),
    (dict(missing=(sorted(WORKFLOWS)[0],)), 'missing_required_tests'),
    (dict(pending=(),missing=(sorted(OPTIONAL_CHECKPOINTS)[0],)), 'missing_required_tests'),
    (dict(wrong_reason=True), 'unexpected_skips'),
    (dict(wrong_workflow=True), 'nonpassing_workflow_tests'),
])
def test_unacceptable_evidence_is_not_passed(tmp_path, changes, field):
    report = audit_acceptance(evidence(tmp_path, **changes))
    assert report['software_acceptance'] == 'not_passed'
    assert report[field]


def test_small_collection_not_accepted(tmp_path):
    report = audit_acceptance(evidence(tmp_path, too_few=True))
    assert report['software_acceptance'] == 'not_passed'
    assert report['counts']['tests'] < report['minimum_collection']


@pytest.mark.parametrize('changes,match', [
    (dict(duplicate=True), 'Duplicate'),
    (dict(wrong_count=True), 'counter mismatch'),
])
def test_invalid_report_not_accepted(tmp_path, changes, match):
    with pytest.raises(ValueError, match=match):
        audit_acceptance(evidence(tmp_path, **changes))


@pytest.mark.parametrize('data', [
    b'<not-xml', b'<!DOCTYPE x [<!ENTITY z "a">]><x/>',
    b'<testsuites/>', b'\x00<testsuite/>', b'<x/>',
    b'<testsuite><testsuite><testcase/></testsuite></testsuite>',
])
def test_malformed_or_unsupported_xml(tmp_path, data):
    p = tmp_path/'bad.xml'
    p.write_bytes(data)
    with pytest.raises(ValueError):
        audit_acceptance(p)


def test_xml_budget(tmp_path):
    p = tmp_path/'large.xml'
    with p.open('wb') as stream:
        stream.truncate(MAX_XML_BYTES+1)
    with pytest.raises(ValueError, match='budget'):
        audit_acceptance(p)


def test_cli_default_and_strict_modes(tmp_path, capsys):
    path = evidence(tmp_path)
    assert main(['--junit', str(path)]) == 0
    assert json.loads(capsys.readouterr().out)['checkpoint_verification'] == 'pending'
    assert main(['--junit', str(path), '--require-checkpoints']) == 1
    capsys.readouterr()
    path = evidence(tmp_path, pending=())
    assert main(['--junit', str(path), '--require-checkpoints']) == 0
    capsys.readouterr()
    path = evidence(tmp_path, failure=True)
    assert main(['--junit', str(path)]) == 1
    capsys.readouterr()
    assert main(['--junit', str(tmp_path/'missing.xml')]) == 2
    assert 'Cannot audit' in capsys.readouterr().err
