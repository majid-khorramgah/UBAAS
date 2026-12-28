"""Resolve on-frame event labels without inferring identity from appearance."""
from collections import defaultdict

def labels_for_boxes(boxes,events):
    """boxes: (track_id, subject_id); events: (id,track,subject,participants,code,status).
    Track-specific records attach to that exact track; subject/shared records attach
    only to explicitly assigned subjects. Rejected observations are never active.
    """
    by_track=defaultdict(list);by_subject=defaultdict(list)
    for eid,tid,sid,members,code,status in events:
        if status not in ("pending","approved","draft"):continue
        label=(eid,f"{code} [{status}]")
        if tid is not None:by_track[tid].append(label)
        elif sid is not None:by_subject[sid].append(label)
        else:
            for member in members:by_subject[member].append(label)
    result={}
    for tid,sid in boxes:
        labels=dict(by_track[tid]+(by_subject[sid] if sid is not None else []))
        if labels:result[tid]=tuple(label for _,label in sorted(labels.items()))
    return result
