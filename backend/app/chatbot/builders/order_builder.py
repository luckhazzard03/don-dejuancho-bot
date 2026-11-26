from typing import Any, ClassVar

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.domain.entities.order import Order


class OrderBuilder:
    """Mensajes comerciales asociados a pedidos."""

    STATUS_LABELS: ClassVar[dict[str, str]] = {
        "pending": "Pendiente de aceptacion",
        "accepted": "Aceptado",
        "preparing": "En preparacion",
        "ready": "Listo",
        "dispatched": "En camino",
        "delivered": "Entregado",
        "cancelled": "Cancelado",
        "rejected": "Rechazado",
    }

    @classmethod
    def status_label(cls, order: Order) -> str:
        return cls.STATUS_LABELS.get(
            order.status.value,
            order.status.value,
        )

    @classmethod
    def summary(cls, order: Order) -> dict[str, Any]:
        lines = [
            "*COMIDAS RAPIDAS DON DEJUANCHO*",
            "",
            f"Pedido: {order.order_number}",
            f"Cliente: {order.customer_name}",
            f"Estado: {cls.status_label(order)}",
            "",
        ]

        for item in order.items:
            lines.append(f"{item.quantity} x {item.product_name}")

            for modifier in item.modifiers:
                lines.append(f"  + {modifier.quantity} x {modifier.modifier_name}")

            lines.append(f"${item.line_total.amount:,.2f} COP")

        body = "\n".join(lines)

        if len(body) > 3800:
            body = body[:3800] + "\nResumen parcial."

        body += (
            f"\n\nSubtotal: ${order.subtotal.amount:,.2f} COP"
            f"\nDomicilio: ${order.delivery_fee.amount:,.2f} COP"
            f"\nDescuento: ${order.discount.amount:,.2f} COP"
            f"\n*Total: ${order.total.amount:,.2f} COP*"
        )

        return TextBuilder.build(body)

    @classmethod
    def created(cls, order: Order) -> dict[str, Any]:
        return ButtonBuilder.build(
            f"Tu pedido {order.order_number} fue registrado.\n"
            "Estamos esperando la confirmacion del restaurante.",
            [
                (f"order:{order.id}", "Consultar pedido"),
                ("inicio", "Menu principal"),
            ],
        )
