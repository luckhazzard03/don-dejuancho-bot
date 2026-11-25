from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.domain.exceptions import ValidationError


class PasswordPolicy:
    """Politica de contrasenas para usuarios administrativos."""

    MIN_LENGTH = 12
    MAX_LENGTH = 128

    @classmethod
    def validate(cls, password: str) -> None:
        if not isinstance(password, str):
            raise ValidationError(
                "La contrasena debe ser una cadena de texto.",
                field="password",
            )

        if not password.strip():
            raise ValidationError(
                "La contrasena no puede estar vacia.",
                field="password",
            )

        if len(password) < cls.MIN_LENGTH:
            raise ValidationError(
                "La contrasena debe tener al menos 12 caracteres.",
                field="password",
            )

        if len(password) > cls.MAX_LENGTH:
            raise ValidationError(
                "La contrasena no puede superar 128 caracteres.",
                field="password",
            )


class PasswordHasher:
    """Servicio de hash y verificacion mediante Argon2id."""

    def __init__(
        self,
        password_hash: PasswordHash | None = None,
    ) -> None:
        self._password_hash = (
            password_hash
            if password_hash is not None
            else PasswordHash(
                (
                    Argon2Hasher(
                        time_cost=3,
                        memory_cost=65536,
                        parallelism=4,
                        hash_len=32,
                        salt_len=16,
                    ),
                )
            )
        )

    @staticmethod
    def _is_valid_input(password: str) -> bool:
        return (
            isinstance(password, str) and 0 < len(password) <= PasswordPolicy.MAX_LENGTH
        )

    def hash_password(self, password: str) -> str:
        PasswordPolicy.validate(password)

        return self._password_hash.hash(password)

    def verify_password(
        self,
        password: str,
        hashed_password: str,
    ) -> bool:
        if not self._is_valid_input(password):
            return False

        if not isinstance(hashed_password, str) or not hashed_password:
            return False

        try:
            return self._password_hash.verify(
                password,
                hashed_password,
            )
        except (UnknownHashError, ValueError, TypeError):
            return False

    def verify_and_update(
        self,
        password: str,
        hashed_password: str,
    ) -> tuple[bool, str | None]:
        if not self._is_valid_input(password):
            return False, None

        if not isinstance(hashed_password, str) or not hashed_password:
            return False, None

        try:
            return self._password_hash.verify_and_update(
                password,
                hashed_password,
            )
        except (UnknownHashError, ValueError, TypeError):
            return False, None
