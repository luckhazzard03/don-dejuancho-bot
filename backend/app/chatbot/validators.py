from uuid import UUID


class ActionValidator:
    """Validacion de comandos conversacionales."""

    @staticmethod
    def identifier(value: str) -> UUID:
        return UUID(value)

    @staticmethod
    def quantity(value: str) -> int:
        value = value.strip()

        if not value.isascii() or not value.isdecimal():
            raise ValueError("Ingresa una cantidad numerica.")

        quantity = int(value)

        if not 1 <= quantity <= 100:
            raise ValueError("La cantidad debe estar entre 1 y 100.")

        return quantity

    @staticmethod
    def offset(value: str) -> int:
        if not value.isascii() or not value.isdecimal():
            raise ValueError("Pagina invalida.")

        offset = int(value)

        if not 0 <= offset <= 10000:
            raise ValueError("Pagina invalida.")

        return offset
