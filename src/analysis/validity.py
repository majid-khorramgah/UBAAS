"""Read-only reproducibility checks, not scientific or publication approval."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from src.datasets.manifest import canonical, digest
from src.analysis.behaviour_frequency import FrequencyReport, analyze_frequency
from src.analysis.subject_summary import SubjectReport, analyze_subjects
from src.analysis.spatial_comparison import SpatialReport, compare_segments
from src.analysis.temporal_distribution import TemporalReport, analyze_temporal
from src.analysis.social_interaction import SocialReport, analyze_social
from src.analysis.research_plots import HeatmapReport, build_heatmap
from src.analysis.trajectory_summary import TrajectorySummary, summarize_trajectory

@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    severity: str
    message: str

@dataclass(frozen=True, slots=True)
class ValidityReport:
    report_type: str
    report_sha256: str | None
    recomputed_sha256: str | None
    findings: tuple[Finding, ...]

    @property
    def passed(self):
        return not any(f.severity == 'error' for f in self.findings)

    @property
    def eligible_for_training(self):
        return False

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self), 'passed': self.passed,
                          'research_validation': 'not_assessed', 'eligible_for_training': False})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def audit_report(report, *, manifest=None, points=None, trajectory_settings=None,
                 expected_sha256=None):
    """Recompute from supplied evidence and compare canonical bytes exactly.

    Evidence is caller supplied; neither current database approval nor physical
    calibration accuracy is independently established here.
    """
    findings = [Finding('research_not_assessed', 'warning', 'Scientific validity and current source approval are not assessed.')]
    actual = recomputed = None
    def error(code, message):
        findings.append(Finding(code, 'error', message))
    if expected_sha256 is not None:
        digest(expected_sha256)
    try:
        payload = report.to_json()
        actual = sha256(payload).hexdigest()
    except (AttributeError, TypeError, ValueError, OverflowError):
        error('invalid_serialization', 'Report cannot be serialized canonically.')
        payload = None
    if expected_sha256 is not None and actual != expected_sha256:
        error('digest_mismatch', 'Report differs from supplied expected digest.')
    try:
        if type(report) is FrequencyReport:
            fresh = analyze_frequency(manifest, observations=report.observations)
        elif type(report) is SubjectReport:
            fresh = analyze_subjects(manifest, observations=report.observations)
        elif type(report) is SpatialReport:
            fresh = compare_segments(manifest, tuple(s.segment for s in report.segments), report.assignments)
        elif type(report) is TemporalReport:
            fresh = analyze_temporal(manifest, edges=report.edges, observations=report.observations)
        elif type(report) is SocialReport:
            fresh = analyze_social(manifest, tuple(s.definition for s in report.classes))
        elif type(report) is HeatmapReport:
            fresh = build_heatmap(points, project_id=report.project_id, video_id=report.video_id,
                video_sha256=report.video_sha256, width=report.width, height=report.height,
                columns=report.columns, rows=report.rows, category=report.category)
        elif type(report) is TrajectorySummary:
            if type(trajectory_settings) is not dict:
                raise ValueError('Trajectory settings required')
            fresh = summarize_trajectory(points, **trajectory_settings)
        else:
            raise TypeError('Unsupported report type')
        fresh_payload = fresh.to_json()
        recomputed = sha256(fresh_payload).hexdigest()
        if payload != fresh_payload:
            error('recomputation_mismatch', 'Report differs from recomputed evidence.')
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, ZeroDivisionError):
        error('invalid_evidence', 'Missing, unsupported or invalid evidence/settings.')
    return ValidityReport(type(report).__name__, actual, recomputed, tuple(findings))
