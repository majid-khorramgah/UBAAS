"""Exercise acceptance gate independently of PostgreSQL and Qt."""
from types import SimpleNamespace
import pytest
from scripts import verify_trajectory_acceptance as verifier


@pytest.mark.parametrize('code,log,xml,expected', [
    (0,b'ok','<testsuite tests="1" failures="0" errors="0" skipped="0"/>',True),
    (0,b'Windows fatal exception: code 0x8001010d','<testsuite tests="1" failures="0" errors="0" skipped="0"/>',False),
    (1,b'failed','<testsuite tests="1" failures="1" errors="0" skipped="0"/>',False),
    (0,b'ok','<testsuite tests="1" failures="0" errors="0" skipped="1"/>',False),
    (0,b'ok',None,False),
    (0,b'ok','<testsuite tests="0" failures="0" errors="0" skipped="0"/>',False),
])
def test_gate(tmp_path,monkeypatch,code,log,xml,expected):
    output=tmp_path/'suite.xml'
    def run(*args,**kwargs):
        if xml is not None:
            output.write_text(xml)
        return SimpleNamespace(returncode=code,stdout=log)
    monkeypatch.setattr(verifier.subprocess,'run',run)
    assert verifier.run_suite(['tests/test_example.py'],output)['passed'] is expected
