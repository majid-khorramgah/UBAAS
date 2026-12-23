from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src.annotation import BehaviourEventDraft, ValidationStatus
from src.services.behaviour_domain_service import BehaviourDomainService
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


def test_submit_preserves_inferred_subject():
    session = Mock()
    session.get.return_value = SimpleNamespace(project_id=1)
    service = BehaviourDomainService(session)
    service.annotations = Mock()
    service.annotations.create_event.return_value = SimpleNamespace(
        id=9, project_id=1, video_id=2, behaviour_category_id=3,
        start_time=0, end_time=4, subject_id=7, track_id=8,
        segment_id=None, confidence=None, notes=None, validation_status='pending')
    result = service.submit(BehaviourEventDraft(1, 2, 3, 0, 4, track_id=8))
    assert result.draft.subject_id == 7
    assert result.status is ValidationStatus.PENDING
    assert not result.eligible_for_training
    service.annotations.create_event.assert_called_once_with(video_id=2,
        behaviour_category_id=3, start_time=0, end_time=4, subject_id=None,
        track_id=8, segment_id=None, confidence=None, notes=None)
    session.commit.assert_not_called()


@pytest.mark.parametrize('video,error', [(None, EntityNotFoundError),
    (SimpleNamespace(project_id=99), InvalidAnnotationError)])
def test_scope_rejected_before_write(video, error):
    session = Mock()
    session.get.return_value = video
    service = BehaviourDomainService(session)
    service.annotations = Mock()
    with pytest.raises(error):
        service.submit(BehaviourEventDraft(1, 2, 3, 0, 4))
    service.annotations.create_event.assert_not_called()
