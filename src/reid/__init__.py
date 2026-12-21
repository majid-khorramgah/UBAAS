"""Appearance-only person re-identification contracts."""
from .models import AppearanceEmbedding, ModelIdentity, ObservationKey, ReIDInput, cosine_similarity
from .interfaces import ReIDError, ReIDExtractor

__all__ = ['AppearanceEmbedding', 'ModelIdentity', 'ObservationKey', 'ReIDInput', 'cosine_similarity', 'ReIDError', 'ReIDExtractor']

from .osnet import OSNetConfig, OSNetExtractor
__all__ += ['OSNetConfig', 'OSNetExtractor']
