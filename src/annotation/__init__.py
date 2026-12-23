"""Behaviour annotation domain."""
from .domain import (BehaviourDomainError, BehaviourEventDraft,
                     BehaviourEventSnapshot, BehaviourWriter, ValidationStatus)

__all__ = ['BehaviourDomainError', 'BehaviourEventDraft', 'BehaviourEventSnapshot',
           'BehaviourWriter', 'ValidationStatus']

from .ethogram import EthogramDefinition, overlap_conflict
__all__ += ['EthogramDefinition', 'overlap_conflict']

from .domain import EventKind
from .temporal import active_at, overlaps
__all__ += ['EventKind', 'active_at', 'overlaps']

from .multi_subject import MultiSubjectEventDraft, MultiSubjectEventSnapshot
__all__ += ['MultiSubjectEventDraft', 'MultiSubjectEventSnapshot']

from .operational import (OperationalProfile, OperationalEvidence, EvidenceCue,
                          OperationalRule, operational_rule, validate_operational_event)
from .ethogram import social_group_definitions
__all__ += ["OperationalProfile", "OperationalEvidence", "EvidenceCue", "OperationalRule",
            "operational_rule", "validate_operational_event", "social_group_definitions"]

from .segment_association import (SegmentWindow, SegmentResolution, SegmentResolutionStatus,
                                  SegmentLinkSnapshot, resolve_segments)
__all__ += ["SegmentWindow", "SegmentResolution", "SegmentResolutionStatus",
            "SegmentLinkSnapshot", "resolve_segments"]

from .validation import Severity, ValidationFinding, ValidationReport, ValidationEvent, validate_event
__all__ += ["Severity", "ValidationFinding", "ValidationReport", "ValidationEvent", "validate_event"]

from .selection import (SelectionContext, SelectionMode, SubjectChoice, TrackChoice,
                        SelectionToken, SelectionCatalog)
__all__ += ["SelectionContext", "SelectionMode", "SubjectChoice", "TrackChoice",
            "SelectionToken", "SelectionCatalog"]

from .event_editing import EventCategoryChoice, EventEditTarget, ManualEventRequest
__all__ += ["EventCategoryChoice", "EventEditTarget", "ManualEventRequest"]

from .timeline import (TimelineOperation, TimelineSegmentPolicy, TimelineEvent,
                       TimelineSnapshot, TimelineEdit, TimelineRow, edited_interval, layout_rows)
__all__ += ["TimelineOperation", "TimelineSegmentPolicy", "TimelineEvent", "TimelineSnapshot",
            "TimelineEdit", "TimelineRow", "edited_interval", "layout_rows"]

from .batch import (BatchDraft, MAX_BATCH_SIZE, ShortcutBinding, ShortcutMap, EthogramRow, EthogramChange)
__all__ += ["BatchDraft","MAX_BATCH_SIZE","ShortcutBinding","ShortcutMap","EthogramRow","EthogramChange"]

from .event_metadata import (MAX_NOTE_LENGTH, FieldOperation, ConfidenceFilter, NotesPatch,
    ConfidencePatch, MetadataEdit, EventMetadataSnapshot, changed_values, filter_confidence,
    validate_notes, validate_confidence)
__all__ += ["MAX_NOTE_LENGTH","FieldOperation","ConfidenceFilter","NotesPatch","ConfidencePatch",
    "MetadataEdit","EventMetadataSnapshot","changed_values","filter_confidence","validate_notes","validate_confidence"]
