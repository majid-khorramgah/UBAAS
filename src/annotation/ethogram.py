"""Validated editable ethogram metadata; dimensions are not global exclusions."""
from dataclasses import dataclass, field
from .ethogram_extensions import normalize_fields, normalize_shortcuts
import re

from .operational import operational_rule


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
    operational_profile: str | None = None
    parent_code: str | None = None
    event_kind: str = "any"
    alternate_shortcuts: list = field(default_factory=list)
    custom_fields: dict = field(default_factory=dict)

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
        if self.operational_profile is not None:
            rule = operational_rule(self.operational_profile)
            if (self.code != rule.code or self.dimension != rule.dimension
                    or self.exclusive_group is not None):
                raise ValueError("Operational profile requires its own code/dimension and no exclusive group")
            object.__setattr__(self, "operational_profile", rule.profile.value)
        if self.parent_code is not None:
            token(self.parent_code, "parent code")
            if self.parent_code==self.code:raise ValueError("Behaviour cannot parent itself")
        if self.event_kind not in ("any","point","state"):raise ValueError("Choose any, point or state")
        object.__setattr__(self,"alternate_shortcuts",normalize_shortcuts(self.shortcut,self.alternate_shortcuts))
        object.__setattr__(self,"custom_fields",normalize_fields(self.custom_fields))
        if type(self.is_active) is not bool:
            raise ValueError('is_active must be boolean')


def overlap_conflict(a: EthogramDefinition, b: EthogramDefinition) -> bool:
    """Potential conflict only; temporal overlap is evaluated separately."""
    return a.code != b.code and a.exclusive_group is not None and a.exclusive_group == b.exclusive_group


def social_group_definitions() -> tuple[EthogramDefinition, EthogramDefinition]:
    """Proposed built-in definitions. Installation is explicitly project-scoped."""
    from .operational import RULES
    return tuple(
        EthogramDefinition(rule.code, rule.name, rule.definition, rule.dimension,
                           color=color, operational_profile=rule.profile.value)
        for rule, color in zip(RULES, ("#E67E22", "#8E44AD"))
    )
