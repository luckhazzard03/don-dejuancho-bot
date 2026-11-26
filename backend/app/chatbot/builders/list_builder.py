from typing import Any


class ListBuilder:
    """Construye menus interactivos."""

    @staticmethod
    def build(
        body: str,
        button: str,
        section: str,
        rows: list[tuple[str, str, str]],
    ) -> dict[str, Any]:
        if not body.strip() or len(body) > 1024:
            raise ValueError("Contenido invalido.")

        if not button.strip() or len(button) > 20:
            raise ValueError("Boton invalido.")

        if not section.strip() or len(section) > 24:
            raise ValueError("Seccion invalida.")

        if not 1 <= len(rows) <= 10:
            raise ValueError("Se requieren entre 1 y 10 opciones.")

        options = []
        identifiers = set()

        for identifier, title, description in rows:
            if not identifier.strip() or len(identifier) > 200:
                raise ValueError("Identificador invalido.")

            if not title.strip() or len(title) > 24:
                raise ValueError("Titulo invalido.")

            if len(description) > 72:
                raise ValueError("Descripcion demasiado extensa.")

            if identifier in identifiers:
                raise ValueError("Opcion duplicada.")

            identifiers.add(identifier)

            options.append(
                {
                    "id": identifier,
                    "title": title,
                    "description": description,
                }
            )

        return {
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body},
                "action": {
                    "button": button,
                    "sections": [
                        {
                            "title": section,
                            "rows": options,
                        }
                    ],
                },
            },
        }
