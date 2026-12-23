# Editable Ethogram (12.2)
Use EthogramService(session).create(project_id, EthogramDefinition(...)) and edit(project_id, category_id, spec, expected_version=...). Caller commits or rolls back. Codes are immutable; deactivate rather than delete. Active shortcuts are unique within a project through this service; one ASCII letter/digit, case insensitive. Dimension and optional exclusive group are configurable identifiers. Same-group distinct labels are potential conflicts, not automatic rejection. Sequential and concurrent events remain separate records; temporal validation is deferred to 12.3/12.7. Existing repository APIs remain for compatibility and are not a complete enforcement boundary; use EthogramService for new editing UI. Event repository captures category metadata on creation and explicit category reassignment. Legacy events retain NULL (unknown historical definition); no fabricated backfill. Reassignment replaces the snapshot; full event revision history is deferred to 12.7. Consumers must read the snapshot rather than current category for historical semantics. No shortcut GUI binding or model training changes yet. Migration 1220a1e00001 adds metadata and snapshot; downgrade refuses loss of populated metadata. No dependency changes.


## Phase 12.5 — Optional SOCIAL/GROUP profiles

The proposed SOCIAL_V1 and GROUP_V1 profiles have distinct dimensions and
structured evidence requirements. They are explicitly installed/adopted in a
project using the versioned EthogramService and never silently applied to past
events. See [operational definitions](SOCIAL_GROUP_OPERATIONAL_DEFINITIONS.md).
