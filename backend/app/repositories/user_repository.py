from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.user_repository import UserRepository
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.user_mapper import UserMapper
from app.models.role import Role as RoleModel
from app.models.user import User as UserModel


class SQLAlchemyUserRepository(UserRepository):
    """Persistencia de usuarios administrativos."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load_roles(self) -> dict[int, UserRole]:
        statement = select(RoleModel).order_by(
            RoleModel.id.asc(),
        )

        models = self._session.scalars(statement).all()
        roles = {}

        for model in models:
            try:
                roles[model.id] = UserRole(model.code)
            except ValueError as exc:
                raise ValidationError(
                    "Existe un rol desconocido en la base de datos.",
                    field="role",
                ) from exc

        return roles

    def _get_mapper(self) -> UserMapper:
        return UserMapper(self._load_roles())

    def _get_active_role_id(self, role: UserRole) -> int:
        if not isinstance(role, UserRole):
            raise ValidationError(
                "Rol de usuario invalido.",
                field="role",
            )

        statement = select(RoleModel.id).where(
            RoleModel.code == role.value,
            RoleModel.active.is_(True),
        )

        role_id = self._session.scalars(statement).one_or_none()

        if role_id is None:
            raise ValidationError(
                "El rol no existe o se encuentra inactivo.",
                field="role",
            )

        return role_id

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "El limite debe estar entre 1 y 500.",
                field="limit",
            )

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValidationError(
                "El desplazamiento debe ser mayor o igual a cero.",
                field="offset",
            )

    @staticmethod
    def _normalize_email(email: str) -> str:
        if not isinstance(email, str):
            raise ValidationError(
                "El correo debe ser texto.",
                field="email",
            )

        email = email.strip().lower()

        if not email or len(email) > 150:
            raise ValidationError(
                "Correo electronico invalido.",
                field="email",
            )

        return email

    def _base_statement(self, restaurant_id: UUID):
        return select(UserModel).where(
            UserModel.restaurant_id == restaurant_id,
        )

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
        *,
        for_update: bool = False,
    ) -> UserModel | None:
        statement = self._base_statement(
            restaurant_id,
        ).where(
            UserModel.id == entity_id,
        )

        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True,
            )

        return self._session.scalars(statement).one_or_none()

    def _to_domain(
        self,
        model: UserModel | None,
    ) -> User | None:
        if model is None:
            return None

        return self._get_mapper().to_domain(model)

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> User | None:
        return self._to_domain(
            self._get_model(restaurant_id, entity_id),
        )

    def get_by_email(
        self,
        restaurant_id: UUID,
        email: str,
    ) -> User | None:
        email = self._normalize_email(email)

        statement = self._base_statement(
            restaurant_id,
        ).where(
            UserModel.email == email,
        )

        model = self._session.scalars(statement).one_or_none()

        return self._to_domain(model)

    def get_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> User | None:
        if not isinstance(phone, PhoneNumber):
            raise ValidationError(
                "Numero de telefono invalido.",
                field="phone",
            )

        statement = self._base_statement(
            restaurant_id,
        ).where(
            UserModel.phone == phone.value,
        )

        model = self._session.scalars(statement).one_or_none()

        return self._to_domain(model)

    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> User | None:
        return self._to_domain(
            self._get_model(
                restaurant_id,
                entity_id,
                for_update=True,
            ),
        )

    def add(self, entity: User) -> None:
        email = self._normalize_email(entity.email)
        role_id = self._get_active_role_id(entity.role)

        mapper = UserMapper({role_id: entity.role})
        model = mapper.to_model(entity)
        model.email = email

        self._session.add(model)
        self._session.flush()

    def update(self, entity: User) -> None:
        model = self._get_model(
            entity.restaurant_id,
            entity.id,
        )

        if model is None:
            raise NotFoundError("Usuario", entity.id)

        email = self._normalize_email(entity.email)
        role_id = self._get_active_role_id(entity.role)

        mapper = UserMapper({role_id: entity.role})
        mapper.update_model(entity, model)
        model.email = email

        self._session.flush()

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        role: UserRole | None = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        self._validate_pagination(limit, offset)

        statement = self._base_statement(restaurant_id)

        if role is not None:
            if not isinstance(role, UserRole):
                raise ValidationError(
                    "Rol de usuario invalido.",
                    field="role",
                )

            statement = statement.join(
                RoleModel,
                RoleModel.id == UserModel.role_id,
            ).where(
                RoleModel.code == role.value,
            )

        if active_only:
            statement = statement.where(
                UserModel.active.is_(True),
            )

        statement = (
            statement.order_by(
                UserModel.full_name.asc(),
                UserModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        models = self._session.scalars(statement).all()

        if not models:
            return []

        mapper = self._get_mapper()

        return [mapper.to_domain(model) for model in models]

    def count_active_by_role(
        self,
        restaurant_id: UUID,
        role: UserRole,
    ) -> int:
        if not isinstance(role, UserRole):
            raise ValidationError(
                "Rol de usuario invalido.",
                field="role",
            )

        statement = (
            select(func.count())
            .select_from(UserModel)
            .join(
                RoleModel,
                RoleModel.id == UserModel.role_id,
            )
            .where(
                UserModel.restaurant_id == restaurant_id,
                UserModel.active.is_(True),
                RoleModel.code == role.value,
            )
        )

        return self._session.scalars(statement).one()
