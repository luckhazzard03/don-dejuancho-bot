from typing import Any


class ButtonBuilder:
    """Construye mensajes con botones interactivos."""

    @staticmethod
    def build(
        body: str,
        buttons: list[tuple[str, str]],
    ) -> dict[str, Any]:
        if not body.strip() or len(body) > 1024:
            raise ValueError("Contenido invalido.")

        if not 1 <= len(buttons) <= 3:
            raise ValueError("Se requieren entre 1 y 3 botones.")

        replies = []
        identifiers = set()

        for identifier, title in buttons:
            if not identifier.strip() or len(identifier) > 256:
                raise ValueError("Identificador invalido.")

            if not title.strip() or len(title) > 20:
                raise ValueError("Titulo invalido.")

            if identifier in identifiers:
                raise ValueError("Boton duplicado.")

            identifiers.add(identifier)

            replies.append(
                {
                    "type": "reply",
                    "reply": {
                        "id": identifier,
                        "title": title,
                    },
                }
            )

        return {
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body},
                "action": {"buttons": replies},
            },
        }
