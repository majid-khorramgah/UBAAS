
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import BehaviourCategory, Project


class BehaviourCategoryRepository:
    """Database operations for Ethogram categories."""

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        project_id: int,
        code: str,
        name: str,
        definition: str | None = None,
        color: str = "#3498DB",
        shortcut: str | None = None,
        is_active: bool = True,
    ) -> BehaviourCategory:

        category = BehaviourCategory(
            project_id=project_id,
            code=code,
            name=name,
            definition=definition,
            color=color,
            shortcut=shortcut,
            is_active=is_active,
        )

        self.session.add(category)
        self.session.flush()

        return category

    def get_by_id(
        self,
        category_id: int,
    ) -> BehaviourCategory | None:

        statement = select(BehaviourCategory).where(
            BehaviourCategory.id == category_id
        )

        return self.session.scalar(statement)

    def get_by_code(
        self,
        project_id: int,
        code: str,
    ) -> BehaviourCategory | None:

        statement = select(BehaviourCategory).where(
            BehaviourCategory.project_id == project_id,
            BehaviourCategory.code == code,
        )

        return self.session.scalar(statement)

    def get_by_project(
        self,
        project_id: int,
        active_only: bool = False,
    ) -> list[BehaviourCategory]:

        statement = select(BehaviourCategory).where(
            BehaviourCategory.project_id == project_id
        )

        if active_only:
            statement = statement.where(
                BehaviourCategory.is_active.is_(True)
            )

        statement = statement.order_by(BehaviourCategory.name)

        return list(self.session.scalars(statement).all())

    def update(
        self,
        category_id: int,
        **fields,
    ) -> BehaviourCategory | None:

        allowed_fields = {
            "name",
            "definition",
            "color",
            "shortcut",
            "is_active",
        }

        project_id = self.session.scalar(select(BehaviourCategory.project_id).where(BehaviourCategory.id == category_id))
        if project_id is None:
            return None
        self.session.scalar(select(Project.id).where(Project.id == project_id).with_for_update())
        category = self.session.scalar(select(BehaviourCategory).where(BehaviourCategory.id == category_id).with_for_update().execution_options(populate_existing=True))
        if category is None:
            return None

        changed = False
        for field, value in fields.items():
            if field not in allowed_fields:
                raise ValueError(
                    f"Field '{field}' cannot be updated."
                )

            changed |= getattr(category, field) != value
            setattr(category, field, value)
        if changed:
            category.definition_version += 1

        self.session.flush()

        return category

    def delete(self, category_id: int) -> bool:

        category = self.get_by_id(category_id)

        if category is None:
            return False

        self.session.delete(category)
        self.session.flush()

        return True
