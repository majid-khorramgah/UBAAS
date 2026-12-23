import pytest
from scripts.verify_manual_annotation_acceptance import assess

@pytest.mark.parametrize('code,log,tag,expected',[(0,'','',True),(1,'','',False),(0,'Windows fatal exception','',False),(0,'','<skipped/>',False),(0,'','<failure/>',False),(0,'','<error/>',False)])
def test_assessment(tmp_path,code,log,tag,expected):
    path=tmp_path/'junit.xml'
    path.write_text(f'<testsuite tests="1" failures="{int(tag=="<failure/>")}" errors="{int(tag=="<error/>")}" skipped="{int(tag=="<skipped/>")}"><testcase classname="tests.test_example" name="test_one">{tag}</testcase></testsuite>')
    assert (assess(path,log,code,('test_example.py',))['software_acceptance']=='passed') is expected

@pytest.mark.parametrize('content',['','<broken','<testsuite tests="0" failures="0" errors="0" skipped="0"/>'])
def test_invalid_or_empty(tmp_path,content):
    path=tmp_path/'junit.xml';path.write_text(content)
    assert assess(path,'',0,())['software_acceptance']=='failed'

def test_missing_module(tmp_path):
    path=tmp_path/'junit.xml';path.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase classname="test_a" name="test_a"/></testsuite>')
    assert assess(path,'',0,('test_b.py',))['missing_test_modules']==['test_b.py']
