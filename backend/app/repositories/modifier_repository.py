from uuid import UUID

from sqlalchemy import and_, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.exceptions import NotFoundError
from app.domain.interfaces.modifier_repository import ModifierRepository
from app.mappers.modifier_mapper import ModifierGroupMapper, ModifierMapper
from app.models.modifier import Modifier as ModifierModel
from app.models.modifier import ModifierGroup as ModifierGroupModel
from app.models.modifier import ProductModifierGroup


class SQLAlchemyModifierRepository(ModifierRepository):
    """Persistencia de grupos y modificadores del catalogo."""

    def __init__(
        self,
        session: Session,
        group_mapper: ModifierGroupMapper | None = None,
        modifier_mapper: ModifierMapper | None = None,
    ) -> None:
        self._session = session
        self._group_mapper = (
            group_mapper if group_mapper is not None else ModifierGroupMapper()
        )
        self._modifier_mapper = (
            modifier_mapper if modifier_mapper is not None else ModifierMapper()
        )

    def _get_group_model(
        self,
        restaurant_id: UUID,
        group_id: UUID,
    ) -> ModifierGroupModel | None:
        statement = select(ModifierGroupModel).where(
            ModifierGroupModel.restaurant_id == restaurant_id,
            ModifierGroupModel.id == group_id,
        )

        return self._session.scalars(statement).one_or_none()

    def _get_modifier_model(
        self,
        restaurant_id: UUID,
        modifier_id: UUID,
    ) -> ModifierModel | None:
        statement = select(ModifierModel).where(
            ModifierModel.restaurant_id == restaurant_id,
            ModifierModel.id == modifier_id,
        )

        return self._session.scalars(statement).one_or_none()

    def get_group_by_id(
        self,
        restaurant_id: UUID,
        group_id: UUID,
    ) -> ModifierGroup | None:
        model = self._get_group_model(restaurant_id, group_id)

        if model is None:
            return None

        return self._group_mapper.to_domain(model)

    def get_modifier_by_id(
        self,
        restaurant_id: UUID,
        modifier_id: UUID,
    ) -> Modifier | None:
        model = self._get_modifier_model(
            restaurant_id,
            modifier_id,
        )

        if model is None:
            return None

        return self._modifier_mapper.to_domain(model)

    def list_groups_by_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[ModifierGroup]:
        statement = (
            select(ModifierGroupModel)
            .join(
                ProductModifierGroup,
                and_(
                    ProductModifierGroup.restaurant_id
                    == ModifierGroupModel.restaurant_id,
                    ProductModifierGroup.group_id == ModifierGroupModel.id,
                ),
            )
            .where(
                ModifierGroupModel.restaurant_id == restaurant_id,
                ProductModifierGroup.restaurant_id == restaurant_id,
                ProductModifierGroup.product_id == product_id,
            )
        )

        if active_only:
            statement = statement.where(
                ModifierGroupModel.active.is_(True),
            )

        statement = statement.order_by(
            ModifierGroupModel.name.asc(),
            ModifierGroupModel.id.asc(),
        )

        models = self._session.scalars(statement).all()

        return [self._group_mapper.to_domain(model) for model in models]

    def list_modifiers_by_group(
        self,
        restaurant_id: UUID,
        group_id: UUID,
        *,
        selectable_only: bool = True,
    ) -> list[Modifier]:
        statement = select(ModifierModel).where(
            ModifierModel.restaurant_id == restaurant_id,
            ModifierModel.group_id == group_id,
        )

        if selectable_only:
            statement = statement.join(
                ModifierGroupModel,
                and_(
                    ModifierGroupModel.restaurant_id == ModifierModel.restaurant_id,
                    ModifierGroupModel.id == ModifierModel.group_id,
                ),
            ).where(
                ModifierModel.active.is_(True),
                ModifierModel.available.is_(True),
                ModifierGroupModel.active.is_(True),
            )

        statement = statement.order_by(
            ModifierModel.name.asc(),
            ModifierModel.id.asc(),
        )

        models = self._session.scalars(statement).all()

        return [self._modifier_mapper.to_domain(model) for model in models]

    def get_modifiers_by_ids(
        self,
        restaurant_id: UUID,
        modifier_ids: tuple[UUID, ...],
        *,
        for_update: bool = False,
    ) -> list[Modifier]:
        if not modifier_ids:
            return []

        unique_ids = tuple(dict.fromkeys(modifier_ids))

        statement = (
            select(ModifierModel)
            .where(
                ModifierModel.restaurant_id == restaurant_id,
                ModifierModel.id.in_(unique_ids),
            )
            .order_by(ModifierModel.id.asc())
        )

        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True,
            )

        models = self._session.scalars(statement).all()

        return [self._modifier_mapper.to_domain(model) for model in models]

    def add_group(self, group: ModifierGroup) -> None:
        self._session.add(
            self._group_mapper.to_model(group),
        )
        self._session.flush()

    def update_group(self, group: ModifierGroup) -> None:
        model = self._get_group_model(
            group.restaurant_id,
            group.id,
        )

        if model is None:
            raise NotFoundError("Grupo de modificadores", group.id)

        self._group_mapper.update_model(group, model)
        self._session.flush()

    def add_modifier(self, modifier: Modifier) -> None:
        self._session.add(
            self._modifier_mapper.to_model(modifier),
        )
        self._session.flush()

    def update_modifier(self, modifier: Modifier) -> None:
        model = self._get_modifier_model(
            modifier.restaurant_id,
            modifier.id,
        )

        if model is None:
            raise NotFoundError("Modificador", modifier.id)

        self._modifier_mapper.update_model(modifier, model)
        self._session.flush()

    def assign_group_to_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        group_id: UUID,
    ) -> None:
        statement = (
            insert(ProductModifierGroup)
            .values(
                restaurant_id=restaurant_id,
                product_id=product_id,
                group_id=group_id,
            )
            .on_conflict_do_nothing(
                constraint="uq_product_modifier_group",
            )
        )

        self._session.execute(statement)
        self._session.flush()

    def remove_group_from_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        group_id: UUID,
    ) -> None:
        statement = delete(ProductModifierGroup).where(
            ProductModifierGroup.restaurant_id == restaurant_id,
            ProductModifierGroup.product_id == product_id,
            ProductModifierGroup.group_id == group_id,
        )

        self._session.execute(statement)
        self._session.flush()
