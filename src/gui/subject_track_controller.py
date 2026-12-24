"""Scoped adapter for researcher-managed subjects and tracks; no identity inference."""
class SubjectTrackController:
    def __init__(self, subjects, tracks):
        self.subjects, self.tracks = subjects, tracks
        self.scope = None
        self.subject_rows = self.track_rows = ()

    def load(self, project, video):
        self.scope = None
        self.subject_rows = self.track_rows = ()
        if any(type(x) is not int or x <= 0 for x in (project, video)):
            raise ValueError('Positive project and video IDs required')
        subjects = tuple(self.subjects.list_subjects(project, status='all', limit=1000))
        tracks = tuple(self.tracks.list_tracks(project, video, status='all', limit=1000))
        if any(s.project_id != project for s in subjects) or any(t.project_id != project or t.video_id != video for t in tracks):
            raise ValueError('Scope mismatch')
        self.scope = (project, video)
        self.subject_rows, self.track_rows = subjects, tracks

    def change(self, kind, operation, row=None, **kwargs):
        if self.scope is None:
            raise ValueError('Load a database scope first')
        if kind not in ('subject', 'track'):
            raise ValueError('Unknown entity')
        service = self.subjects if kind == 'subject' else self.tracks
        args = self.scope[:1] if kind == 'subject' else self.scope
        rows = self.subject_rows if kind == 'subject' else self.track_rows
        allowed = {'create','update','archive','restore'}
        if kind == 'track': allowed |= {'assign_subject','reassign_subject','detach_subject'}
        if operation not in allowed: raise ValueError('Unknown operation')
        if operation != 'create':
            if not any(row is r for r in rows): raise ValueError('Select a current row')
            args += (row.subject_id if kind == 'subject' else row.track_id,)
            kwargs['expected_revision'] = row.revision
        if operation in ('reassign_subject','detach_subject'):
            kwargs['expected_subject_id'] = row.subject_id
        if operation in ('assign_subject','reassign_subject','detach_subject'):
            if kwargs.get('confirmed') is not True: raise ValueError('Explicit confirmation required')
        result = getattr(service, operation)(*args, **kwargs)
        # Invalidate old snapshots after a successful write, even if refresh fails.
        self.subject_rows = self.track_rows = ()
        return result
