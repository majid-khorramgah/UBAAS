# Phase 6.3.1 — Detection Database Architecture

## Scope

Add PostgreSQL persistence *schema* (SQLAlchemy models and additive Alembic
migration) for raw, model-generated detections. No GUI integration, detector
processing changes, write repository, automatic identity linking or approved
annotation generation is introduced. Existing seven core tables and their
columns are unchanged. The only existing model change is a reverse relationship
on Video plus the new imports. The raw detection adapter still works without a
session. No dependency beyond the already consolidated `requirements.txt` is
required.

## Relationships and ownership

```mermaid
erDiagram
    PROJECTS ||--o{ VIDEOS : contains
    VIDEOS ||--o{ DETECTION_RUNS : has
    DETECTION_RUNS ||--o{ DETECTION_FRAMES : processes
    DETECTION_FRAMES ||--o{ DETECTIONS : records
```

A run processes one existing video; project identity is derived through that
video. Re-executions or alternative detector configurations create separate
runs even when processing the same frame indices. `detection_frames` is a
processed-frame envelope, rather than a table containing image blobs. If a
successfully processed frame has no detections, its envelope still exists;
absence of an envelope means the frame was not recorded. Failure must not be
silently manufactured as an empty successful result. All three new entities use
bigint primary keys to accommodate frame-level growth. The foreign key to
`videos.id` retains the existing integer type.

## Tables

### `detection_runs` — ORM `DetectionRun`

| Field | Type / meaning |
|---|---|
| `id` | Bigint PK |
| `video_id` | Integer FK → videos.id; indexed |
| `backend` | Nonblank detector/backend identifier |
| `model_name` | Nonblank name, e.g. yolo11n.pt |
| `model_version` | Nonblank user/system version or immutable asset ID |
| `weights_sha256` | Nullable lowercase 64-character hexadecimal SHA-256 |
| `source_sha256` | Nullable lowercase SHA-256 source identifier |
| `configuration` | Required JSONB object for flexible inference parameters |
| `environment` | Required JSONB object for package versions, hardware/device metadata |
| `timestamp_basis` | Required: `nominal_fps`, `pts`, or `provided` |
| `status` | `pending` (default), `running`, `completed`, `failed`, `cancelled` |
| `started_at`, `finished_at` | Nullable time-zone-aware timestamps; finish cannot precede start and requires a start |
| `created_at`, `updated_at` | Existing TimestampMixin conventions |

A run is a provenance snapshot, not an identifier for the future behaviour
model registry. The optional hashes are checked for format, not computed or
verified at schema level. For local weighted research runs, the persistence
service should record the actual weight hash and relevant environment. The
status vocabulary and timestamp order are enforced; run lifecycle transitions
and immutable provenance after processing are future repository/service rules.
Avoid storing credentials or unnecessary personal data in JSONB fields.

### `detection_frames` — ORM `DetectionFrame`

| Field | Type / meaning |
|---|---|
| `id` | Bigint PK |
| `run_id` | Bigint FK → detection_runs.id |
| `frame_index` | Nonnegative zero-based original video frame number |
| `timestamp_seconds` | Finite nonnegative seconds, interpreted using run timestamp basis |
| `frame_width`, `frame_height` | Positive integer original image dimensions |
| `processing_time_ms` | Nonnegative finite elapsed adapter time, milliseconds |
| `created_at` | Time-zone-aware database insertion time |

Uniqueness: `(run_id, frame_index)`; index: `(run_id, timestamp_seconds)` for
range queries. Different runs may contain the same frame index. `nominal_fps`
records the current playback engine's frame index/FPS convention, not verified
VFR presentation timestamps. Use `pts` only when actual presentation timing
has been verified; `provided` denotes a documented external timestamp source.

### `detections` — ORM `DetectionRecord`

| Field | Type / meaning |
|---|---|
| `id` | Bigint PK |
| `frame_id` | Bigint FK → detection_frames.id |
| `detection_index` | Nonnegative detection ordinal within this frame |
| `class_id` | Nonnegative class ID |
| `class_name` | Nonblank label |
| `confidence` | Float in [0, 1] |
| `x1`, `y1`, `x2`, `y2` | XYXY original-image pixel coordinates |
| `created_at` | Time-zone-aware database insertion time |

Uniqueness: `(frame_id, detection_index)`. Geometry checks enforce finite
coordinates, nonnegative top-left corner and positive area. Bounds against
frame width/height involve the parent frame; they are already enforced in the
in-memory `DetectionResult` and must be checked again by the upcoming write
repository before insert/update. The PostgreSQL checks do **not** by themselves
compare cross-table frame bounds. No separate one-to-one `bounding_boxes`
table is introduced for raw detections: these four columns belong to the raw
observation. A later editable/track bounding-box schema can reference the raw
observation without modifying it. No `track_id` or `subject_id` exists here.

## Transaction and privacy rules

- The next repository must convert each complete `DetectionResult` and persist
  the frame envelope and all its rows within the caller's transaction. No
  service-level automatic commit is allowed.
- Store raw detections as predictions; approved annotations and revision history
  are separate. Do not overwrite or delete prior runs just to compare models.
- Deletion of a video intentionally cascades to its runs, frames and observations;
  deletion of a run cascades to its frames and detections. This follows the
  existing foreign-key deletion policy. A deliberately deleted run loses its
  predictions; recovery requires a database backup. No source video or image
  bytes are stored in the new tables.
- The new schema is PostgreSQL-specific (JSONB and PostgreSQL CHECK syntax).
  Large real-video workloads, indexing strategy refinements and retention policy
  require later profiling.

## Migration and acceptance

The new migration is `30b6c3d00101`, down revision `09c2033c1458`. The old
migration is unchanged. Before applying to a database with valuable research
data, back up and verify the target database. From the repository root with
its correct database URL and the PostgreSQL service running:

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python -m pytest tests/test_detection_database_schema.py -v
python -m pytest tests/ -q
```

Expected `current`: `30b6c3d00101 (head)`. Do not generate another migration
with `alembic revision --autogenerate` for these provided changes.
The downgrade drops all three detection tables and their data. It was tested
only against an isolated disposable database; never use downgrade just to
verify a live database. `alembic check` is a useful drift check but does not
replace the constraint/integrity tests.

## Actual review verification (2026-12-20)

- PostgreSQL 16.2, temporary isolated UTF-8 test database (no user's real data).
- Applied the existing core migration, inserted an existing-project sentinel,
  applied the new migration, ran the 42 PostgreSQL schema tests, downgraded in
  the disposable database, and upgraded again.
- Sentinel row preserved through upgrade and downgrade. All three new tables
  were removed on downgrade, then restored on re-upgrade; no old tables were
  dropped. Alembic check reported no new upgrade operations after upgrades.
- New tests: 42 passed in 0.66 s. Tests cover new tables and indexes, provenance,
  relations, empty frames, repeated runs, uniqueness, invalid values including
  NaN/infinity, missing parents and database cascade deletion; test rows are
  rolled back.
- Existing user-reported Windows regression: 263 passed in 18.12 s at phase
  6.2.3. The next local count should increase by 42 if the same test inventory
  and opt-in real model environment are used.

Next step: 6.3.2 — Detection Repository, including transactional frame/result
storage, validation of box bounds and run/model/timestamp consistency, query
operations and duplicate handling.

### Full regression result

The complete test suite was then executed against the migrated disposable
PostgreSQL 16.2 database with a genuine trusted YOLO11n local checkpoint and
upstream sample via the existing real-inference opt-in. **305 passed in
4.97 seconds** (42 additional tests over the user-reported 263-test baseline).
The user's real Windows database was not accessed; local migration and tests
remain the acceptance gate. Without the real-model opt-in, two existing tests
are expected to skip. The temporary review server required no project
dependency or change to Docker configuration.


## Phase 7.7 — Persistence integration

Completed detection runs now support independent raw tracker executions
through TrackingPersistenceService. Lifecycle-enabled TrackingResult
objects can be stored and reconstructed against their exact original
DetectionFrame and DetectionRecord evidence. Algorithm identities are
session local; existing research Track and Subject entities remain
separate. See [Tracking Persistence](TRACKING_PERSISTENCE.md) for
the schema, migration, transaction boundaries, replay API and verification.
