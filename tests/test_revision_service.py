from types import SimpleNamespace
import pytest
from src.services.revision_service import replay_history, RevisionService
from src.services.exceptions import ValidationError
from test_manual_bounding_box import persisted_scope


def entry(n, op, x=10, active=True):
    return SimpleNamespace(revision=n, operation=op, x1=0,y1=0,x2=x,y2=x,is_active=active)


def test_replay():
    current, undo, redo = replay_history([entry(1,'create'),entry(2,'correct',20),entry(3,'undo')])
    assert current == ((0,0,10,10),True)
    assert redo == [((0,0,20,20),True)]


def test_branch():
    _, _, redo = replay_history([entry(1,'create'),entry(2,'correct',20),entry(3,'undo'),entry(4,'correct',30)])
    assert not redo


@pytest.mark.parametrize('rows', [[],[entry(2,'create')],[entry(1,'undo')],[entry(1,'create'),entry(2,'redo')],[entry(1,'create'),entry(2,'undo',20,False)]])
def test_invalid(rows):
    with pytest.raises(ValidationError):
        replay_history(rows)


def test_persistent_undo_redo(persisted_scope):
    svc,*scope = persisted_scope
    rev = RevisionService(svc._session_factory)
    approval = dict(confirmed=True,reviewer_id='researcher',reason='review')
    box = svc.create(*scope,frame_number=25,coordinates=(0,0,10,10),**approval)
    box = svc.change(*scope,box.box_id,operation='correct',expected_revision=1,coordinates=(0,0,20,20),**approval)
    box = rev.apply(*scope,box.box_id,operation='undo',expected_revision=2,**approval)
    assert box.coordinates == (0,0,10,10)
    with pytest.raises(ValidationError):
        rev.apply(*scope,box.box_id,operation='redo',expected_revision=2,**approval)
    box = rev.apply(*scope,box.box_id,operation='redo',expected_revision=3,**approval)
    assert box.coordinates == (0,0,20,20)
    box = rev.apply(*scope,box.box_id,operation='undo',expected_revision=4,**approval)
    box = rev.apply(*scope,box.box_id,operation='undo',expected_revision=5,**approval)
    assert not box.is_active
    box = rev.apply(*scope,box.box_id,operation='redo',expected_revision=6,**approval)
    assert box.is_active
    assert len(svc.history(*scope,box.box_id)) == 7
