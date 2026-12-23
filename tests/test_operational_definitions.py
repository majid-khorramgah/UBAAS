"""Pure protocol rules: distinct dimensions and explicit researcher evidence."""
from dataclasses import FrozenInstanceError, replace

import pytest

from src.annotation import (BehaviourDomainError, BehaviourEventDraft, EvidenceCue,
    MultiSubjectEventDraft, OperationalEvidence, OperationalProfile,
    operational_rule, overlap_conflict, social_group_definitions, validate_operational_event)


SOCIAL = OperationalProfile.SOCIAL_V1
GROUP = OperationalProfile.GROUP_V1


def evidence(profile=SOCIAL, cue=EvidenceCue.GESTURE_AND_RESPONSE):
    return OperationalEvidence(profile, (cue,), "  A visibly gestures and B responds.  ")


def test_defaults_distinct_dimensions_and_no_exclusion():
    social, group = social_group_definitions()
    assert social.code == "SOCIAL" and group.code == "GROUP"
    assert social.dimension == "SOCIAL_INTERACTION"
    assert group.dimension == "GROUP_MEMBERSHIP"
    assert social.definition != group.definition and social.color != group.color
    assert social.exclusive_group is group.exclusive_group is None
    assert not overlap_conflict(social, group)
    assert social.operational_profile == SOCIAL.value
    assert group.operational_profile == GROUP.value


@pytest.mark.parametrize("profile", [SOCIAL, GROUP])
def test_rule_accepts_each_positive_cue(profile):
    for cue in operational_rule(profile).included_cues:
        item = evidence(profile, cue)
        assert item.profile is profile
        assert item.cues == (cue,)
        assert item.observation == "A visibly gestures and B responds."
        assert OperationalEvidence.from_record(item.to_record()) == item


@pytest.mark.parametrize("profile,cue", [
    (SOCIAL, EvidenceCue.COORDINATED_MOVEMENT),
    (SOCIAL, EvidenceCue.SHARED_ACTIVITY_COORDINATION),
    (SOCIAL, EvidenceCue.COORDINATED_STOP_START),
    (GROUP, EvidenceCue.RECIPROCAL_COMMUNICATION),
    (GROUP, EvidenceCue.GESTURE_AND_RESPONSE),
    (GROUP, EvidenceCue.DIRECTED_PHYSICAL_EXCHANGE),
    *[(profile,cue) for profile in (SOCIAL,GROUP) for cue in
      (EvidenceCue.PROXIMITY_ONLY,EvidenceCue.PARALLEL_MOVEMENT_ONLY,EvidenceCue.UNCERTAIN)],
])
def test_invalid_or_insufficient_evidence(profile, cue):
    with pytest.raises(BehaviourDomainError):
        evidence(profile, cue)


@pytest.mark.parametrize("value", [None, "", "   ", "a"*2001, "\x00", "\ud800", 42])
def test_invalid_observation(value):
    with pytest.raises(BehaviourDomainError):
        OperationalEvidence(SOCIAL, (EvidenceCue.GESTURE_AND_RESPONSE,), value)


@pytest.mark.parametrize("cues", [[], "GESTURE_AND_RESPONSE", ["UNKNOWN"],
                                 ["GESTURE_AND_RESPONSE","GESTURE_AND_RESPONSE"], [None]])
def test_invalid_cues(cues):
    with pytest.raises(BehaviourDomainError):
        OperationalEvidence(SOCIAL, cues, "observed")


def test_evidence_is_canonical_and_immutable():
    cues = [EvidenceCue.GESTURE_AND_RESPONSE,EvidenceCue.DIRECTED_PHYSICAL_EXCHANGE]
    result = OperationalEvidence(SOCIAL,cues,"observed")
    cues.clear()
    assert result.cues == (EvidenceCue.DIRECTED_PHYSICAL_EXCHANGE,EvidenceCue.GESTURE_AND_RESPONSE)
    with pytest.raises(FrozenInstanceError):
        result.observation = "changed"
    record = result.to_record()
    record["cues"].clear()
    assert len(result.cues) == 2


@pytest.mark.parametrize("record", [None, {}, {"profile":"SOCIAL_V1","cues":[],"observation":"x","extra":3}])
def test_malformed_record(record):
    with pytest.raises(BehaviourDomainError):
        OperationalEvidence.from_record(record)


@pytest.mark.parametrize("profile", ["SOCIAL", "GROUP_V2", None, [], 12])
def test_unknown_profile(profile):
    with pytest.raises(BehaviourDomainError):
        operational_rule(profile)


@pytest.mark.parametrize("field,value", [("dimension","OTHER"),("code","GROUP"),("exclusive_group","SHARED")])
def test_bound_definition_fields(field,value):
    with pytest.raises(ValueError):
        replace(social_group_definitions()[0], **{field:value})


def test_project_text_remains_editable():
    spec = replace(social_group_definitions()[0], name="Local interaction",
                   definition="Local instructions for recording reciprocal observable evidence")
    assert spec.operational_profile == SOCIAL.value


@pytest.mark.parametrize("profile,ev,shared,start,end", [
    (SOCIAL, None, True, 1, 2),
    (SOCIAL, evidence(), False, 1, 2),
    (GROUP, evidence(), True, 1, 2),
    (GROUP, evidence(GROUP,EvidenceCue.COORDINATED_MOVEMENT), True, 1, 1),
    (SOCIAL, evidence(), True, -1, 2),
    (SOCIAL, evidence(), True, 3, 2),
    (SOCIAL, evidence(), True, 0, float("inf")),
    (SOCIAL, evidence(), True, False, 2),
    (None, evidence(), True, 1, 2),
])
def test_reject_invalid_operational_event(profile,ev,shared,start,end):
    with pytest.raises(BehaviourDomainError):
        validate_operational_event(profile,ev,is_multi_subject=shared,start_time=start,end_time=end)


@pytest.mark.parametrize("profile,ev,start,end", [
    (SOCIAL,evidence(),1,1),
    (SOCIAL,evidence(),1,2),
    (GROUP,evidence(GROUP,EvidenceCue.COORDINATED_MOVEMENT),0,1e-8),
    (None,None,0,0),
])
def test_valid_operational_event(profile,ev,start,end):
    validate_operational_event(profile,ev,is_multi_subject=True,start_time=start,end_time=end)


def test_shared_draft_evidence_type_and_backward_compatibility():
    event = BehaviourEventDraft.interval(1,2,3,1,2)
    assert MultiSubjectEventDraft(event,(2,1)).operational_evidence is None
    ev = evidence()
    assert MultiSubjectEventDraft(event,(2,1),ev).operational_evidence == ev
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventDraft(event,(1,2),{})
