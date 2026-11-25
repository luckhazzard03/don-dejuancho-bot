from dataclasses import dataclass, field
from uuid import UUID

from app.core.authentication.password_hasher import PasswordHasher
from app.core.authentication.token_manager import TokenClaims, TokenManager
from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import AuthenticationError
from app.domain.interfaces.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class AuthResult:
    access_token: str = field(repr=False)
    expires_in: int
    user_id: UUID
    restaurant_id: UUID
    full_name: str
    role: UserRole
    token_type: str = "bearer"


class AuthService:
    """Autenticacion de empleados del restaurante."""

    def __init__(
        self,
        uow: UnitOfWork,
        password_hasher: PasswordHasher,
        token_manager: TokenManager,
    ) -> None:
        self._uow = uow
        self._password_hasher = password_hasher
        self._token_manager = token_manager
        self._dummy_hash = password_hasher.hash_password(
            "dummy-password-not-used-for-login"
        )

    def login(
        self,
        restaurant_id: UUID,
        email: str,
        password: str,
    ) -> AuthResult:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(restaurant_id)

            user = (
                self._uow.users.get_by_email(
                    restaurant_id,
                    email.strip().lower(),
                )
                if restaurant is not None
                else None
            )

            hashed_password = (
                user.password_hash if user is not None else self._dummy_hash
            )

            valid = self._password_hasher.verify_password(
                password,
                hashed_password,
            )

            if (
                not valid
                or restaurant is None
                or not restaurant.active
                or user is None
                or not user.active
            ):
                raise AuthenticationError("Credenciales de acceso invalidas.")

            token = self._token_manager.create_access_token(
                user.id,
                user.restaurant_id,
                user.role,
            )

            return AuthResult(
                access_token=token,
                expires_in=self._token_manager.expires_in_seconds,
                user_id=user.id,
                restaurant_id=user.restaurant_id,
                full_name=user.full_name,
                role=user.role,
            )

    def validate_claims(
        self,
        claims: TokenClaims,
    ) -> User:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(claims.restaurant_id)

            user = self._uow.users.get_by_id(
                claims.restaurant_id,
                claims.user_id,
            )

            if (
                restaurant is None
                or not restaurant.active
                or user is None
                or not user.active
                or user.role != claims.role
            ):
                raise AuthenticationError("Credenciales de acceso invalidas.")

            return user
