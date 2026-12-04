from getpass import getpass

from email_validator import validate_email
from sqlalchemy import select

from app.core.authentication.password_hasher import PasswordHasher
from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.models.restaurant import Restaurant
from app.models.user import User


class PasswordResetter:
    """Restablecimiento seguro de contrasenas administrativas."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._hasher = PasswordHasher()

    def reset(self, email: str, password: str) -> None:
        email = validate_email(
            email.strip(),
            check_deliverability=False,
        ).normalized.lower()

        password_hash = self._hasher.hash_password(password)

        manager = DatabaseManager(self._settings)

        try:
            with manager.create_session() as session, session.begin():
                restaurant = session.scalar(
                    select(Restaurant).where(
                        Restaurant.slug == self._settings.business_slug,
                        Restaurant.active.is_(True),
                    )
                )

                if restaurant is None:
                    raise RuntimeError("Restaurante no disponible.")

                user = session.scalar(
                    select(User)
                    .where(
                        User.email == email,
                        User.restaurant_id == restaurant.id,
                        User.active.is_(True),
                    )
                    .with_for_update()
                )

                if user is None:
                    raise RuntimeError("Usuario activo no encontrado.")

                user.password_hash = password_hash

            print("Contrasena actualizada correctamente.")

        finally:
            manager.dispose()


def main() -> None:
    email = input("Correo electronico: ")

    password = getpass("Nueva contrasena: ")
    confirmation = getpass("Confirmar contrasena: ")

    if password != confirmation:
        raise SystemExit("Las contrasenas no coinciden.")

    PasswordResetter().reset(email, password)


if __name__ == "__main__":
    main()
