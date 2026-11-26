from typing import Any

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.domain.entities.cart import Cart


class ReceiptBuilder:
    """Construye el resumen comercial del carrito."""

    @staticmethod
    def cart_summary(cart: Cart) -> dict[str, Any]:
        if cart.is_empty:
            return TextBuilder.build(
                "Tu carrito esta vacio. Escribe menu para consultar nuestros productos."
            )

        lines = ["*TU CARRITO*", ""]

        for index, item in enumerate(cart.items, start=1):
            lines.append(f"{index}. {item.quantity} x {item.product_name}")

            for modifier in item.modifiers:
                lines.append(f"   + {modifier.quantity} x {modifier.name}")

            lines.append(f"   ${item.subtotal.amount:,.2f} COP")

        lines.extend(
            [
                "",
                f"*Subtotal: ${cart.subtotal.amount:,.2f} COP*",
                f"Cantidad de productos: {cart.total_quantity}",
                "El domicilio se calcula por separado.",
            ]
        )

        body = "\n".join(lines)

        if len(body) > 4096:
            body = (
                body[:3800]
                + "\n\nResumen parcial."
                + f"\nSubtotal: ${cart.subtotal.amount:,.2f} COP"
            )

        return TextBuilder.build(body)

    @staticmethod
    def cart_actions(cart: Cart) -> dict[str, Any]:
        if cart.is_empty:
            return ButtonBuilder.build(
                "Agrega productos a tu carrito.",
                [("menu", "Ver menu")],
            )

        return ButtonBuilder.build(
            "Que deseas hacer con tu carrito?",
            [
                ("menu", "Agregar productos"),
                ("checkout", "Continuar pedido"),
                ("clear_cart", "Vaciar carrito"),
            ],
        )
