# Phase 12.5 — Distinct SOCIAL and GROUP operational definitions

## Proposed research codebook, version 1

This is a configurable **proposed observation protocol**, not a universal or empirically
validated definition of social behaviour or group identity. It intentionally separates
an observable interaction from an observed interval of coordinated group activity.

| Property | SOCIAL | GROUP |
| --- | --- | --- |
| Operational profile | SOCIAL_V1 | GROUP_V1 |
| Dimension | SOCIAL_INTERACTION | GROUP_MEMBERSHIP |
| Research question | What directed exchange occurred? | Which known participants visibly coordinated an activity, and when? |
| Inclusion | A visible directed exchange between at least two identified research subjects | Observable coordination or sustained joint activity of at least two identified research subjects |
| Evidence cues | RECIPROCAL_COMMUNICATION; GESTURE_AND_RESPONSE; DIRECTED_PHYSICAL_EXCHANGE | COORDINATED_MOVEMENT; SHARED_ACTIVITY_COORDINATION; COORDINATED_STOP_START |
| Exclusion | Proximity only, inferred speech or relationships, unconfirmed co-movement | Proximity only, parallel movement without coordination, or a single social exchange alone |
| Timing | Instantaneous or duration event | Positive observed duration |
| Participant policy | Two or more distinct active Subject IDs | Two or more distinct active Subject IDs |
| Exclusive group | None | None |

Only record visible, researcher-confirmed evidence: a conversation inferred from
mere proximity, a group inferred only from adjacent walking paths, or relationships
inferred from appearance are not sufficient. For an interaction with an untracked or
unidentified participant, these strict shared-event profiles are not applicable until
identity and evidence can be recorded; preserve the observation separately under
the project's uncertainty/custom coding protocol. No identity guess is permitted.
There is no arbitrary minimum time or distance threshold in V1; GROUP requires a
nonzero interval, and the researcher must establish real observed coordination.
Define any study-specific thresholds before collecting reference annotations.

### Timing and coexistence example

- 00:12–00:40: A and B visibly coordinate their walk: GROUP.
- 00:18–00:22: A gestures, B visibly responds: SOCIAL.
- 00:23: A exchanges a visible gesture with B: instantaneous SOCIAL.
- A may also have an independent WALK or PHONE annotation.

SOCIAL does not imply GROUP, and GROUP does not imply SOCIAL; both may overlap
with the same or differing memberships when independent criteria are observed.
Do not infer membership from a SOCIAL event or manufacture a social event from GROUP.
Group membership is the set of participants for this event, not a persistent group ID.

## Activate the protocol in a project

Migration `1250a1e00001` adds a nullable `behaviour_categories.operational_profile`
after `1240a1e00001`. Existing projects, definitions, and event snapshots are not
rewritten or retrospectively classified. All software paths still support legacy
unprofiled ethogram categories; such events are not evidence of V1 compliance.

Preview (read-only, replace 1 with the selected project's database ID):

```powershell
python -m scripts.install_social_group_ethogram --project-id 1
```

Explicitly install both missing defaults:

```powershell
python -m scripts.install_social_group_ethogram --project-id 1 --apply
```

Installation is project-scoped, atomic and idempotent. It never silently overwrites
or reactivates existing categories. An existing unprofiled SOCIAL or GROUP causes
the apply operation to refuse the installation entirely. Inspect the preview,
compare the current codebook, and explicitly adopt the profile with a versioned
edit only after researcher approval. For example (illustrative IDs/version):

```python
from src.annotation import social_group_definitions
from src.database.connection import SessionLocal
from src.services import EthogramService

with SessionLocal() as session, session.begin():
    service = EthogramService(session)
    social_spec, group_spec = social_group_definitions()
    # Use the actual category ID/version from the preview and review the proposed
    # wording. This explicitly changes the definition for FUTURE events only.
    service.edit(project_id=1, category_id=12, spec=social_spec, expected_version=1)
    # If GROUP already exists unprofiled, explicitly adopt it as well.
    service.install_social_group(1)
```

Use the versioned EthogramService for further definition edits. Display name,
definition text, colour and shortcut may be customized within the profile.
The profile fixes its code, dimension, participant policy and evidence rules;
profile removal/switching via the service is forbidden. Archiving remains supported.
Historical event snapshots, including legacy events without a profile, remain intact.
No database migration automatically installs categories or changes historical labels.

## Submit a profiled event

```python
from src.annotation import (
    BehaviourEventDraft, MultiSubjectEventDraft,
    OperationalProfile, OperationalEvidence, EvidenceCue,
)
from src.database.connection import SessionLocal
from src.services import MultiSubjectEventService

# IDs are illustrative; replace with actual project/video/category/subject IDs.
with SessionLocal() as session, session.begin():
    service = MultiSubjectEventService(session)
    social = BehaviourEventDraft.interval(1, 7, 12, 18.0, 22.0)
    evidence = OperationalEvidence(
        OperationalProfile.SOCIAL_V1,
        (EvidenceCue.GESTURE_AND_RESPONSE,),
        "A points at the crossing; B visibly responds with a nod.",
    )
    event = service.submit(MultiSubjectEventDraft(social, (1, 4), evidence))
    assert event.operational_evidence == evidence
    assert not event.eligible_for_training  # pending researcher review
```

GROUP uses the GROUP_V1 profile with appropriate coordination evidence and a
positive duration; a SOCIAL cue cannot be used as GROUP evidence. Every
operational event requires matching typed cues and a nonempty observation
description (1–2000 characters). Unknown, duplicate, contradictory or insufficient
cues such as PROXIMITY_ONLY, PARALLEL_MOVEMENT_ONLY and UNCERTAIN cannot satisfy
either profile. Evidence records are attested by researchers, not interpreted or
automatically verified from image content. Cues are not confidence scores.
A new event remains pending; approval alone does not establish scientific validity.

## Persistence and compatibility

- Category metadata has an explicit versioned profile; event-time snapshot JSON
  contains the original definition/version and immutable structured
  `operational_evidence` (profile, cues, observation).
- Shared event creation inserts its shared marker before links and still uses the
  Phase 12.4 atomic savepoint, scoped membership, and deferred cardinality checks.
- Checks protect the category/profile/dimension relationship and event snapshot
  shape, including shared scope, matching evidence profile, nonempty cue array
  and positive GROUP duration. The binding trigger checks a new/reclassified
  event against the category and blocks replacement of profiled snapshots.
  Historic unprofiled rows remain reviewable after adoption.
- The application validates the exact cue vocabulary and researcher-entered
  observation; database shape checks are not a semantic evidence verifier.
  Direct administrative SQL is not a substitute for the annotation API.
- Ordinary creation and reclassification cannot bypass enabled profiles.
  The existing shared-event edit guard remains; group-aware revisions are
  a later phase. Base video/subject lookups preserve evidence in snapshots.
- Downgrade is refused when operational profiles or event snapshots exist.
  Empty schema downgrade/re-upgrade is supported.

## Boundaries

No model is trained and no permanent groups or social networks are inferred.
Visual cues are protocol-defined researcher observations; the software cannot
verify that an observation is true or that all selected people were visible.
The protocol does not introduce per-participant roles, untracked counterpart
identity, automatic duration estimates, inter-rater agreement, or global overlap
exclusion. GUI bindings, segmentation enhancements (12.6), and validation/revision
contracts (12.7) are addressed separately. Scientific validation needs reference
annotations, coder training and agreement analysis in the target study.

## Verification

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_operational_definitions.py tests/test_operational_event_service.py -q
python -m pytest tests/ -q -rs
```

No new Python dependencies.
