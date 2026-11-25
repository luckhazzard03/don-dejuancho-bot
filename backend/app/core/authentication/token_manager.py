from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from jwt.exceptions import InvalidTokenError

from app.domain.enums.user_role import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    ValidationError,
)


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Informacion validada de un token de acceso."""

    user_id: UUID
    restaurant_id: UUID
    role: UserRole
    token_id: UUID
    issued_at: datetime
    expires_at: datetime
    token_type: str = "access"


class TokenManager:
    """Generacion y validacion de tokens JWT."""

    ALGORITHM = "HS256"
    ISSUER = "don-dejuancho-api"
    AUDIENCE = "don-dejuancho-staff"
    TOKEN_TYPE = "access"
    MAX_TOKEN_LENGTH = 4096

    REQUIRED_CLAIMS = (
        "sub",
        "restaurant_id",
        "role",
        "jti",
        "iat",
        "nbf",
        "exp",
        "iss",
        "aud",
        "type",
    )

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        expire_minutes: int = 30,
    ) -> None:
        if (
            not isinstance(secret_key, str)
            or len(secret_key.encode("utf-8")) < 32
            or not secret_key.strip()
        ):
            raise ValidationError(
                "La clave JWT debe tener al menos 32 bytes.",
                field="secret_key",
            )

        if algorithm != self.ALGORITHM:
            raise ValidationError(
                "Algoritmo JWT no permitido.",
                field="algorithm",
            )

        if (
            isinstance(expire_minutes, bool)
            or not isinstance(expire_minutes, int)
            or not 1 <= expire_minutes <= 1440
        ):
            raise ValidationError(
                "Tiempo de expiracion JWT invalido.",
                field="expire_minutes",
            )

        self._secret_key = secret_key
        self._algorithm = algorithm
        self._expire_minutes = expire_minutes

    @property
    def expires_in_seconds(self) -> int:
        return self._expire_minutes * 60

    def create_access_token(
        self,
        user_id: UUID,
        restaurant_id: UUID,
        role: UserRole,
    ) -> str:
        if not isinstance(user_id, UUID):
            raise ValidationError(
                "Identificador de usuario invalido.",
                field="user_id",
            )

        if not isinstance(restaurant_id, UUID):
            raise ValidationError(
                "Identificador de restaurante invalido.",
                field="restaurant_id",
            )

        if not isinstance(role, UserRole):
            raise ValidationError(
                "Rol de usuario invalido.",
                field="role",
            )

        now = datetime.now(UTC)

        expires_at = now + timedelta(minutes=self._expire_minutes)

        payload = {
            "sub": str(user_id),
            "restaurant_id": str(restaurant_id),
            "role": role.value,
            "jti": str(uuid4()),
            "iat": now,
            "nbf": now,
            "exp": expires_at,
            "iss": self.ISSUER,
            "aud": self.AUDIENCE,
            "type": self.TOKEN_TYPE,
        }

        return jwt.encode(
            payload,
            self._secret_key,
            algorithm=self._algorithm,
        )

    def decode_access_token(
        self,
        token: str,
    ) -> TokenClaims:
        if (
            not isinstance(token, str)
            or not token
            or len(token) > self.MAX_TOKEN_LENGTH
        ):
            raise AuthenticationError("Token de acceso invalido o expirado.")

        try:
            payload = jwt.decode(
                token,
                self._secret_key,
                algorithms=[self._algorithm],
                issuer=self.ISSUER,
                audience=self.AUDIENCE,
                options={
                    "require": list(self.REQUIRED_CLAIMS),
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_nbf": True,
                    "verify_iss": True,
                    "verify_aud": True,
                    "strict_aud": True,
                },
            )

            if payload["type"] != self.TOKEN_TYPE:
                raise ValueError("Tipo de token invalido.")

            for claim in ("iat", "nbf", "exp"):
                if type(payload[claim]) is not int:
                    raise ValueError("Fecha JWT invalida.")

            if not (payload["iat"] <= payload["nbf"] < payload["exp"]):
                raise ValueError("Vigencia JWT invalida.")

            if payload["exp"] - payload["iat"] > self.expires_in_seconds:
                raise ValueError("Vigencia JWT excedida.")

            return TokenClaims(
                user_id=UUID(payload["sub"]),
                restaurant_id=UUID(payload["restaurant_id"]),
                role=UserRole(payload["role"]),
                token_id=UUID(payload["jti"]),
                issued_at=datetime.fromtimestamp(
                    payload["iat"],
                    tz=UTC,
                ),
                expires_at=datetime.fromtimestamp(
                    payload["exp"],
                    tz=UTC,
                ),
            )

        except (
            InvalidTokenError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OverflowError,
            OSError,
        ):
            raise AuthenticationError("Token de acceso invalido o expirado.") from None
