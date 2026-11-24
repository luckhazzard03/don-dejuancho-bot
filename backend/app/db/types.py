from enum import StrEnum

from sqlalchemy import Enum


def enum_type(
    enum_class: type[StrEnum],
    name: str,
) -> Enum:
    """Construye un tipo Enum reutilizable para SQLAlchemy."""

    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda enum: [item.value for item in enum],
    )
