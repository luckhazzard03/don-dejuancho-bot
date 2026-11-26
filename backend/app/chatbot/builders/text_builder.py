from typing import Any


class TextBuilder:
    """Construye mensajes de texto."""

    @staticmethod
    def build(text: str) -> dict[str, Any]:
        text = text.strip()

        if not text or len(text) > 4096:
            raise ValueError("Texto invalido.")

        return {
            "type": "text",
            "text": {
                "body": text,
                "preview_url": False,
            },
        }
