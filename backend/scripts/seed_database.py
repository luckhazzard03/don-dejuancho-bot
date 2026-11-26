from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.domain.enums.user_role import UserRole
from app.models.restaurant import Restaurant
from app.models.role import Role


class DatabaseSeeder:
    """Inicializa los datos basicos del restaurante."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def run(self) -> None:
        manager = DatabaseManager(self._settings)

        role_names = {
            UserRole.SUPERADMIN: "Superadministrador",
            UserRole.OWNER: "Propietario",
            UserRole.ADMIN: "Administrador",
            UserRole.CASHIER: "Cajero",
            UserRole.KITCHEN: "Cocina",
            UserRole.DISPATCHER: "Despachador",
        }

        try:
            with manager.create_session() as session, session.begin():
                for role, name in role_names.items():
                    existing = session.scalar(
                        select(Role).where(Role.code == role.value)
                    )

                    if existing is None:
                        session.add(
                            Role(
                                code=role.value,
                                name=name,
                                active=True,
                            )
                        )

                restaurant = session.scalar(
                    select(Restaurant).where(
                        Restaurant.slug == self._settings.business_slug
                    )
                )

                if restaurant is None:
                    session.add(
                        Restaurant(
                            name=self._settings.business_name,
                            slug=self._settings.business_slug,
                            timezone=self._settings.business_timezone,
                            currency=self._settings.business_currency,
                            phone=self._settings.business_phone or None,
                            active=True,
                        )
                    )

            print("Database seed completed.")

        finally:
            manager.dispose()


if __name__ == "__main__":
    DatabaseSeeder().run()
