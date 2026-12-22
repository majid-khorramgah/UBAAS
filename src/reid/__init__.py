"""Appearance-only person re-identification contracts."""
from .models import AppearanceEmbedding, ModelIdentity, ObservationKey, ReIDInput, cosine_similarity
from .interfaces import ReIDError, ReIDExtractor

__all__ = ['AppearanceEmbedding', 'ModelIdentity', 'ObservationKey', 'ReIDInput', 'cosine_similarity', 'ReIDError', 'ReIDExtractor']

from .osnet import OSNetConfig, OSNetExtractor
__all__ += ['OSNetConfig', 'OSNetExtractor']

from .extraction import ExtractionPolicy, SkippedObservation, FrameAppearanceResult, extract_frame_appearance
__all__ += ['ExtractionPolicy', 'SkippedObservation', 'FrameAppearanceResult', 'extract_frame_appearance']

from .gallery import AppearanceGallery, TrackKey
__all__ += ['AppearanceGallery', 'TrackKey']

from .matching import SimilarityResult, compare_tracks
__all__ += ['SimilarityResult', 'compare_tracks']

from .candidates import TrackEndpoint, ContinuityProposal, propose_continuity
__all__ += ["TrackEndpoint", "ContinuityProposal", "propose_continuity"]

from .candidate_batch import (
    CONTINUITY_CANDIDATE_PROTOCOL, TrackSpan, CandidatePolicy, RankedContinuityProposal,
    CandidateBatch, collect_track_spans, generate_continuity_candidates,
)
__all__ += [
    'CONTINUITY_CANDIDATE_PROTOCOL', 'TrackSpan', 'CandidatePolicy',
    'RankedContinuityProposal', 'CandidateBatch', 'collect_track_spans',
    'generate_continuity_candidates',
]

from .review import (
    CandidateReviewQueue, ReviewAction, ReviewCase, ReviewConflictError,
    ReviewEvent, ReviewStatus, ReviewSummary,
)
__all__ += [
    'CandidateReviewQueue', 'ReviewAction', 'ReviewCase', 'ReviewConflictError',
    'ReviewEvent', 'ReviewStatus', 'ReviewSummary',
]

from .evaluation import (ReferenceLabel, ContinuityPair, ReferencePair,
                         EvaluationReference, EvaluationCounts, evaluate_candidates)
__all__ += ['ReferenceLabel', 'ContinuityPair', 'ReferencePair',
            'EvaluationReference', 'EvaluationCounts', 'evaluate_candidates']

from .reference_dataset import ReferenceDataset, load_reference_dataset
__all__ += ['ReferenceDataset', 'load_reference_dataset']

from .evaluation_metrics import EvaluationMetrics, calculate_evaluation_metrics
__all__ += ['EvaluationMetrics', 'calculate_evaluation_metrics']

from .ranking_evaluation import (RANKING_EVALUATION_PROTOCOL, RankingAtK,
                                 CandidateRankingEvaluation, evaluate_candidate_ranking)
__all__ += ['RANKING_EVALUATION_PROTOCOL', 'RankingAtK',
            'CandidateRankingEvaluation', 'evaluate_candidate_ranking']

from .policy_evaluation import (POLICY_EVALUATION_PROTOCOL, PolicyEvaluationCase,
                                PolicyCaseMetadata, CasePolicyEvaluation, MacroMetric,
                                PolicyTrial, PolicyEvaluationReport, build_candidate_policy_grid,
                                evaluate_candidate_policies, select_candidate_policy)
__all__ += ['POLICY_EVALUATION_PROTOCOL', 'PolicyEvaluationCase', 'PolicyCaseMetadata',
            'CasePolicyEvaluation', 'MacroMetric', 'PolicyTrial', 'PolicyEvaluationReport',
            'build_candidate_policy_grid', 'evaluate_candidate_policies', 'select_candidate_policy']

from .error_analysis import (ERROR_ANALYSIS_PROTOCOL, PairOutcome, MissReason,
                             PairDiagnostic, MissReasonCount, ErrorAnalysisReport,
                             analyze_candidate_errors)
__all__ += ['ERROR_ANALYSIS_PROTOCOL', 'PairOutcome', 'MissReason', 'PairDiagnostic',
            'MissReasonCount', 'ErrorAnalysisReport', 'analyze_candidate_errors']

from .evaluation_reporting import (EVALUATION_REPORT_PROTOCOL, EXPORT_PROTOCOL,
                                   ResearchEvaluationReport, ExportFile, ExportManifest,
                                   build_research_evaluation_report, export_evaluation_report,
                                   verify_evaluation_export)
__all__ += ['EVALUATION_REPORT_PROTOCOL', 'EXPORT_PROTOCOL', 'ResearchEvaluationReport',
            'ExportFile', 'ExportManifest', 'build_research_evaluation_report',
            'export_evaluation_report', 'verify_evaluation_export']

from .evaluation_reporting import PersistedEvaluationProvenance
__all__ += ['PersistedEvaluationProvenance']
