from getpass import getpass

from email_validator import validate_email
from sqlalchemy import select

from app.core.authentication.password_hasher import PasswordHasher
from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.domain.enums.user_role import UserRole
from app.models.restaurant import Restaurant
from app.models.role import Role
from app.models.user import User


class OwnerCreator:
    """Creacion segura del propietario del restaurante."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._hasher = PasswordHasher()

    def create(
        self,
        full_name: str,
        email: str,
        password: str,
    ) -> None:
        full_name = full_name.strip()

        if not 2 <= len(full_name) <= 150:
            raise ValueError("Nombre invalido.")

        email = validate_email(
            email.strip(),
            check_deliverability=False,
        ).normalized.lower()

        if len(email) > 150:
            raise ValueError("Correo demasiado largo.")

        password_hash = self._hasher.hash_password(password)

        manager = DatabaseManager(self._settings)

        try:
            with manager.create_session() as session, session.begin():
                restaurant = session.scalar(
                    select(Restaurant)
                    .where(Restaurant.slug == self._settings.business_slug)
                    .with_for_update()
                )

                if restaurant is None or not restaurant.active:
                    raise RuntimeError("Restaurante no disponible.")

                role = session.scalar(
                    select(Role).where(
                        Role.code == UserRole.OWNER.value,
                        Role.active.is_(True),
                    )
                )

                if role is None:
                    raise RuntimeError("Rol OWNER no disponible.")

                existing = session.scalar(
                    select(User).where(
                        User.email == email,
                    )
                )

                if existing is not None:
                    raise RuntimeError("El correo ya esta registrado.")

                owner = session.scalar(
                    select(User.id)
                    .where(
                        User.restaurant_id == restaurant.id,
                        User.role_id == role.id,
                    )
                    .limit(1)
                )

                if owner is not None:
                    raise RuntimeError("El restaurante ya tiene propietario.")

                session.add(
                    User(
                        restaurant_id=restaurant.id,
                        role_id=role.id,
                        full_name=full_name,
                        email=email,
                        password_hash=password_hash,
                        active=True,
                        whatsapp_authorized=False,
                    )
                )

            print("Propietario creado correctamente.")

        finally:
            manager.dispose()


def main() -> None:
    full_name = input("Nombre completo: ")
    email = input("Correo electronico: ")

    password = getpass("Contrasena: ")
    confirmation = getpass("Confirmar contrasena: ")

    if password != confirmation:
        raise SystemExit("Las contrasenas no coinciden.")

    OwnerCreator().create(
        full_name,
        email,
        password,
    )


if __name__ == "__main__":
    main()
