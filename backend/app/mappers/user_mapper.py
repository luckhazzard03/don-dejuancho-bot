from collections.abc import Mapping

from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.base_mapper import BaseMapper
from app.models.user import User as UserModel


class UserMapper(BaseMapper[User, UserModel]):
    """Transformacion de usuarios administrativos."""

    def __init__(
        self,
        roles: Mapping[int, UserRole],
    ) -> None:
        self._roles = dict(roles)

        if len(set(self._roles.values())) != len(self._roles):
            raise ValidationError("La configuracion contiene roles duplicados.")

        self._role_ids = {role: role_id for role_id, role in self._roles.items()}

    def _get_role(self, role_id: int) -> UserRole:
        role = self._roles.get(role_id)

        if role is None:
            raise ValidationError("El rol del usuario no esta registrado.")

        return role

    def _get_role_id(self, role: UserRole) -> int:
        role_id = self._role_ids.get(role)

        if role_id is None:
            raise ValidationError("El rol no tiene identificador registrado.")

        return role_id

    def to_domain(self, model: UserModel) -> User:
        return User(
            id=model.id,
            restaurant_id=model.restaurant_id,
            role=self._get_role(model.role_id),
            full_name=model.full_name,
            email=model.email,
            password_hash=model.password_hash,
            phone=PhoneNumber(model.phone) if model.phone else None,
            active=model.active,
            whatsapp_authorized=model.whatsapp_authorized,
        )

    def to_model(self, entity: User) -> UserModel:
        model = UserModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: User,
        model: UserModel,
    ) -> UserModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del usuario no coincide.")

        role_id = self._get_role_id(entity.role)

        model.role_id = role_id
        model.full_name = entity.full_name
        model.email = entity.email
        model.password_hash = entity.password_hash
        model.phone = entity.phone.value if entity.phone else None
        model.active = entity.active
        model.whatsapp_authorized = entity.whatsapp_authorized

        return model
