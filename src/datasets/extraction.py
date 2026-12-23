"""Read-only extraction from a consistent PostgreSQL statement snapshot."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import math
import os
from sqlalchemy import text
from .manifest import DatasetManifest, SampleReference, positive

SQL = """
SELECT ubaas_behaviour_state(e.id) AS state, r.after_state AS approved_state,
       r.action, r.actor, r.reason, v.file_path, v.duration,
       COALESCE((SELECT jsonb_agg(jsonb_build_object('id',t.id,'subject_id',t.subject_id))
          FROM tracks t JOIN subjects s ON s.id=t.subject_id
          WHERE t.video_id=e.video_id AND s.project_id=e.project_id
          AND t.is_active AND s.is_active AND t.start_time<=e.start_time
          AND t.end_time>=e.end_time
          AND (t.id=e.track_id OR (e.is_multi_subject AND EXISTS
             (SELECT 1 FROM event_subjects es WHERE es.event_id=e.id AND es.subject_id=s.id)))), '[]'::jsonb) AS tracks
FROM behavioural_events e JOIN videos v ON v.id=e.video_id AND v.project_id=e.project_id
LEFT JOIN behaviour_event_revisions r ON r.event_id=e.id AND r.revision=e.revision
WHERE e.project_id=:project AND (:video IS NULL OR e.video_id=:video)
ORDER BY e.id LIMIT 100001
"""

@dataclass(frozen=True, slots=True)
class Exclusion:
    event_id: int
    reason: str

@dataclass(frozen=True, slots=True)
class ExtractionResult:
    manifest: DatasetManifest | None
    exclusions: tuple[Exclusion, ...]


def hash_video(path):
    with Path(path).open('rb') as stream:
        before = os.fstat(stream.fileno())
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise OSError('Video changed during hashing')
        return h.hexdigest()


def extract_rows(rows, *, project_id, dataset_id, version, video_hasher=hash_video):
    """Internal adapter for statement rows; not an independent approval authority."""
    positive(project_id)
    positive(version)
    samples, excluded, hashes, seen = [], [], {}, set()
    for i, row in enumerate(rows):
        if i >= 100000:
            raise ValueError('Extraction exceeds row limit')
        s = row['state']
        eid = s['id']
        if s['project_id'] != project_id or eid in seen:
            raise ValueError('Invalid extraction scope or duplicate event')
        seen.add(eid)
        def skip(reason):
            excluded.append(Exclusion(eid, reason))
        if s['validation_status'] != 'approved':
            skip('not_approved'); continue
        if s['revision'] <= 0 or row['action'] != 'approve' or row['approved_state'] != s or not row['actor'] or not row['reason']:
            skip('missing_current_approval'); continue
        definition = s['ethogram_snapshot'] or {}
        dv = definition.get('definition_version')
        if type(dv) is not int or dv <= 0:
            skip('missing_definition'); continue
        duration = row['duration']
        if duration is None or not math.isfinite(duration) or s['end_time'] > duration:
            skip('invalid_video_duration'); continue
        subjects = tuple(s['participant_ids']) if s['is_multi_subject'] else (s['subject_id'],)
        if not subjects or any(x is None for x in subjects) or len(set(subjects)) != len(subjects) or (s['is_multi_subject'] and len(subjects)<2):
            skip('missing_subjects'); continue
        tracks = row['tracks']
        if len(tracks) != len(subjects) or {t['subject_id'] for t in tracks} != set(subjects) or (not s['is_multi_subject'] and tracks[0]['id'] != s['track_id']):
            skip('missing_or_ambiguous_tracks'); continue
        key = (s['video_id'], row['file_path'])
        if key not in hashes:
            try:
                hashes[key] = video_hasher(row['file_path'])
            except OSError:
                hashes[key] = None
        if hashes[key] is None:
            skip('video_unavailable'); continue
        samples.append(SampleReference(project_id,s['video_id'],hashes[key],eid,s['revision'],tuple(sorted(subjects)),tuple(sorted(t['id'] for t in tracks)),s['behaviour_category_id'],dv,s['start_time'],s['end_time']))
    manifest = DatasetManifest(project_id,dataset_id,version,tuple(samples)) if samples else None
    return ExtractionResult(manifest,tuple(excluded))


def extract_approved(session, *, project_id, dataset_id, version, video_id=None):
    """Caller owns transaction; no flush, commit, or database mutation."""
    positive(project_id)
    if video_id is not None:
        positive(video_id)
    with session.no_autoflush:
        rows = session.execute(text(SQL.replace(':video IS NULL','CAST(:video AS INTEGER) IS NULL')), {'project':project_id,'video':video_id}).mappings().all()
    return extract_rows(rows,project_id=project_id,dataset_id=dataset_id,version=version)
