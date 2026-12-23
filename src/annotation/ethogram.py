"""Validated editable ethogram metadata; dimensions are not global exclusions."""
from dataclasses import dataclass
import re


def token(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,49}', value):
        raise ValueError(f'Invalid {label}: expected uppercase identifier')
    return value


@dataclass(frozen=True, slots=True)
class EthogramDefinition:
    code: str
    name: str
    definition: str
    dimension: str
    exclusive_group: str | None = None
    color: str = '#3498DB'
    shortcut: str | None = None
    is_active: bool = True

    def __post_init__(self):
        token(self.code, 'code')
        token(self.dimension, 'dimension')
        if self.exclusive_group is not None:
            token(self.exclusive_group, 'exclusive group')
        for field, limit in [('name', 150), ('definition', 10000)]:
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
                raise ValueError(f'Invalid {field}')
            object.__setattr__(self, field, value.strip())
        if not isinstance(self.color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', self.color):
            raise ValueError('Expected #RRGGBB colour')
        object.__setattr__(self, 'color', self.color.upper())
        if self.shortcut is not None:
            if not isinstance(self.shortcut, str) or not re.fullmatch(r'[A-Za-z0-9]', self.shortcut):
                raise ValueError('Shortcut must be one ASCII letter or digit')
            object.__setattr__(self, 'shortcut', self.shortcut.upper())
        if type(self.is_active) is not bool:
            raise ValueError('is_active must be boolean')


def overlap_conflict(a: EthogramDefinition, b: EthogramDefinition) -> bool:
    """Potential conflict only; temporal overlap is evaluated separately."""
    return a.code != b.code and a.exclusive_group is not None and a.exclusive_group == b.exclusive_group
