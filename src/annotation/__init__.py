"""Behaviour annotation domain."""
from .domain import (BehaviourDomainError, BehaviourEventDraft,
                     BehaviourEventSnapshot, BehaviourWriter, ValidationStatus)

__all__ = ['BehaviourDomainError', 'BehaviourEventDraft', 'BehaviourEventSnapshot',
           'BehaviourWriter', 'ValidationStatus']

from .ethogram import EthogramDefinition, overlap_conflict
__all__ += ['EthogramDefinition', 'overlap_conflict']
