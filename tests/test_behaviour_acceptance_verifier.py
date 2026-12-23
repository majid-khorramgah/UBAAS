"""Acceptance verifier tests use synthetic evidence, never a database."""
from types import SimpleNamespace
import pytest
from scripts import verify_behaviour_acceptance as verifier

CASE = '<testcase classname="test_example" name="test_workflow"/>'

def xml(cases=CASE, tests=1, failures=0, errors=0, skipped=0):
    return f'<testsuites><testsuite tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}">{cases}</testsuite></testsuites>'

def audit(path, **kw):
    return verifier.audit_junit(path,modules=("test_example",),workflows={"test_example::test_workflow"},minimum=1,**kw)

def test_good_evidence(tmp_path):
    p=tmp_path/"j.xml"; p.write_text(xml(),encoding="utf-8")
    result=audit(p)
    assert result["passed"] and result["counts"]["passed"]==1 and len(result["junit_sha256"])==64

@pytest.mark.parametrize("data",[
    "<bad", "<!DOCTYPE testsuite><testsuite/>", xml(CASE+CASE,tests=2),
    xml(tests=2), xml('<testcase name="missing"/>'),
    xml('<testcase classname="test_example" name="test_workflow"><failure/><skipped/></testcase>',failures=1,skipped=1),
])
def test_malformed_evidence(tmp_path,data):
    p=tmp_path/"j.xml"; p.write_text(data,encoding="utf-8")
    with pytest.raises(ValueError): audit(p)

@pytest.mark.parametrize("data",[
    xml("",tests=0),
    xml(CASE.replace("test_workflow","test_other")),
    xml(CASE.replace("test_example","test_other")),
    xml('<testcase classname="test_example" name="test_workflow"><skipped/></testcase>',skipped=1),
    xml('<testcase classname="test_example" name="test_workflow"><failure/></testcase>',failures=1),
    xml('<testcase classname="test_example" name="test_workflow"><error/></testcase>',errors=1),
])
def test_nonpassing_evidence(tmp_path,data):
    p=tmp_path/"j.xml"; p.write_text(data,encoding="utf-8")
    assert not audit(p)["passed"]

@pytest.mark.parametrize("returncode,log,write_xml,expected",[
    (0,b"ok",True,"passed"),
    (1,b"failed",True,"not_passed"),
    (0,b"Windows fatal exception: code 0x8001010d",True,"not_passed"),
    (0,b"ok",False,"not_passed"),
])
def test_runner_exit_and_native_guard(tmp_path,monkeypatch,returncode,log,write_xml,expected):
    monkeypatch.setattr(verifier,"ROOT",tmp_path)
    monkeypatch.setattr(verifier,"MODULES",("test_example",))
    (tmp_path/"tests").mkdir(); (tmp_path/"tests/test_example.py").touch()
    output=tmp_path/"output"
    def run(command,**kwargs):
        if write_xml:
            (output/"junit.xml").write_text(xml(),encoding="utf-8")
        return SimpleNamespace(returncode=returncode,stdout=log)
    monkeypatch.setattr(verifier.subprocess,"run",run)
    def local_audit(p): return real_audit(p,modules=("test_example",),workflows={"test_example::test_workflow"},minimum=1)
    monkeypatch.setattr(verifier,"audit_junit",local_audit)
    report=verifier.run_acceptance(output)
    assert report["software_acceptance"]==expected
    assert (output/"report.json").is_file() and (output/"pytest.log").is_file()

real_audit=verifier.audit_junit

def test_missing_suite_and_no_overwrite(tmp_path,monkeypatch):
    monkeypatch.setattr(verifier,"ROOT",tmp_path)
    report=verifier.run_acceptance(tmp_path/"report")
    assert report["missing_files"] and report["software_acceptance"]=="not_passed"
    with pytest.raises(FileExistsError): verifier.run_acceptance(tmp_path/"report")
