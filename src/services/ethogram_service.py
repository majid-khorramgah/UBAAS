"""Project-scoped ethogram editing. Caller owns commit/rollback."""
from dataclasses import asdict
from sqlalchemy import select
from src.annotation.ethogram import EthogramDefinition, social_group_definitions
from src.database.models import Project, BehaviourCategory


def category_snapshot(category):
    return {key: getattr(category, key) for key in ('code', 'name', 'definition', 'dimension', 'exclusive_group', 'color', 'shortcut', 'is_active', 'definition_version', 'operational_profile')}


class EthogramService:
    def __init__(self, session):
        self.session = session

    def _lock_project(self, project_id):
        if self.session.scalar(select(Project.id).where(Project.id == project_id).with_for_update()) is None:
            raise ValueError('Project not found')

    def list(self, project_id, *, active_only=False):
        query = select(BehaviourCategory).where(BehaviourCategory.project_id == project_id)
        if active_only:
            query = query.where(BehaviourCategory.is_active.is_(True))
        return list(self.session.scalars(query.order_by(BehaviourCategory.code).execution_options(populate_existing=True)))

    def _check(self, project_id, spec, exclude=None):
        for row in self.list(project_id):
            if row.id == exclude:
                continue
            if row.code.upper() == spec.code:
                raise ValueError('Duplicate behaviour code')
            if spec.is_active and row.is_active and spec.shortcut and row.shortcut and row.shortcut.upper() == spec.shortcut:
                raise ValueError('Shortcut already assigned')

    def create(self, project_id, spec):
        if not isinstance(spec, EthogramDefinition):
            raise ValueError('Expected EthogramDefinition')
        self._lock_project(project_id)
        self._check(project_id, spec)
        row = BehaviourCategory(project_id=project_id, **asdict(spec), definition_version=1)
        self.session.add(row)
        self.session.flush()
        return row

    def edit(self, project_id, category_id, spec, *, expected_version):
        if not isinstance(spec, EthogramDefinition):
            raise ValueError('Expected EthogramDefinition')
        self._lock_project(project_id)
        row = self.session.scalar(select(BehaviourCategory).where(BehaviourCategory.id == category_id, BehaviourCategory.project_id == project_id).with_for_update().execution_options(populate_existing=True))
        if row is None:
            raise ValueError('Category outside project or missing')
        if type(expected_version) is not int or row.definition_version != expected_version:
            raise ValueError('Stale ethogram version')
        if spec.code != row.code:
            raise ValueError('Behaviour code is immutable')
        if row.operational_profile is not None and row.operational_profile != spec.operational_profile:
            raise ValueError("An activated operational profile cannot be removed or changed")
        self._check(project_id, spec, row.id)
        fields = asdict(spec)
        if any(getattr(row, k) != v for k, v in fields.items()):
            for k, v in fields.items():
                setattr(row, k, v)
            row.definition_version += 1
            self.session.flush()
        return row

    def install_social_group(self, project_id):
        """Install both defaults atomically, never rewrite existing custom categories.

        Already activated definitions are retained (including archived ones).
        To adopt a legacy category, edit it explicitly with its current version.
        """
        with self.session.begin_nested():
            self._lock_project(project_id)
            rows = {row.code.upper(): row for row in self.list(project_id)}
            installed = []
            for spec in social_group_definitions():
                row = rows.get(spec.code)
                if row is None:
                    row = self.create(project_id, spec)
                elif row.operational_profile != spec.operational_profile:
                    raise ValueError(f"{spec.code} already exists without the required profile; adopt explicitly")
                installed.append(row)
            return tuple(installed)
