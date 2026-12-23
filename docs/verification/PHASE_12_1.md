# Phase 12.1 verification



## Phase 12.1 — Behaviour domain interfaces

- Added immutable event drafts and snapshots, explicit validation status, and a storage-independent writer protocol.
- Added an adapter to the existing AnnotationService, preserving pending creation, project scope, inferred subject and caller-owned transactions. Approval is necessary but not sufficient for training eligibility.
- 27 dedicated tests passed locally (24 domain and 3 mocked adapter tests); PostgreSQL and full Windows regression pending. No schema or dependency changes. Phase 11.8 Windows: 3102 passed; native Qt diagnostic 0x8001010d remains unresolved.
- Next: 12.2 — Editable Ethogram definitions and shortcuts.

Run `python -m pytest tests/test_behaviour_domain.py tests/test_behaviour_domain_service.py -q` and the full suite. Expected total: 3129 if all previous tests continue passing. Mocked adapter tests do not establish database integration.
