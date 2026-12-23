from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src.annotation import EventEditTarget
from src.services.manual_history_service import ManualHistoryService,HistoryRequest,compare_states
from src.services.exceptions import InvalidAnnotationError
from src.services.behaviour_revision_service import StaleBehaviourRevision

T=EventEditTarget(1,2,3,3)
def row(n,action,notes):return SimpleNamespace(revision=n,action=action,after={'revision':n,'notes':notes,'validation_status':'pending'})
def svc(rows):
    s=ManualHistoryService(Mock());s.revisions=Mock();s.revisions.history.return_value=rows;return s
@pytest.mark.parametrize('source',[0,3,4,True,None])
def test_invalid_source(source):
    with pytest.raises(InvalidAnnotationError):HistoryRequest(T,source,'R','reason',True)
@pytest.mark.parametrize('confirmed',[False,1,None])
def test_confirmation(confirmed):
    with pytest.raises(InvalidAnnotationError):HistoryRequest(T,1,'R','reason',confirmed)
def test_compare():assert compare_states({'a':None,'b':2},{'b':3})=={'a':(None,None),'b':(2,3)}
def test_stale():
    with pytest.raises(StaleBehaviourRevision):svc([row(2,'correct','b')]).history(T)
def test_restore():
    s=svc([]);s.restore(HistoryRequest(T,1,'R','reason',True));s.revisions.restore.assert_called_once_with(1,2,3,1,expected_revision=3,actor='R',reason='reason')
def test_preview():
    s=svc([row(1,'submit','a'),row(3,'correct','b')]);assert s.preview(HistoryRequest(T,1,'R','reason',True))['notes']==('b','a');s.revisions.restore.assert_not_called()
def test_undo():
    s=svc([row(1,'submit','a'),row(2,'correct','b'),row(3,'correct','c')]);s.undo(T,actor='R',reason='reason',confirmed=True);assert s.revisions.restore.call_args.args[-1]==2
@pytest.mark.parametrize('action',['approve','reject','restore'])
def test_undo_block(action):
    s=svc([row(2,'correct','a'),row(3,action,'b')]);
    with pytest.raises(InvalidAnnotationError):s.undo(T,actor='R',reason='reason',confirmed=True)
    s.revisions.restore.assert_not_called()
def test_redo():
    s=svc([row(2,'correct','b'),row(3,'restore','a')]);s.redo(T,actor='R',reason='reason',confirmed=True);assert s.revisions.restore.call_args.args[-1]==2
def test_redo_invalidated():
    s=svc([row(2,'restore','a'),row(3,'correct','c')]);
    with pytest.raises(InvalidAnnotationError):s.redo(T,actor='R',reason='reason',confirmed=True)
    s.revisions.restore.assert_not_called()
