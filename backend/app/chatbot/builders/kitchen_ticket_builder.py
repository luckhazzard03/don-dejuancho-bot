from app.chatbot.builders.text_builder import TextBuilder
from app.domain.entities.order import Order


class KitchenTicketBuilder:
    """Construye comandas operativas para cocina."""

    @staticmethod
    def build(order: Order) -> tuple[dict, ...]:
        header = (
            "*COMANDA - DON DEJUANCHO*\n"
            f"Pedido: {order.order_number}\n"
            f"Modalidad: {order.fulfillment_type.value}\n"
            "------------------------"
        )

        lines = []

        for item in order.items:
            lines.append(f"\n*{item.quantity} x {item.product_name}*")

            for modifier in item.modifiers:
                lines.append(f"  + {modifier.quantity} x {modifier.modifier_name}")

            if item.notes:
                lines.append(f"Nota: {item.notes}")

        if order.notes:
            lines.append(f"\nObservaciones: {order.notes}")

        lines.append(f"\nTotal unidades: {order.total_quantity}")

        content = "\n".join(lines)

        return tuple(
            TextBuilder.build(f"{header}\n{content[index : index + 3500]}")
            for index in range(0, len(content), 3500)
        )
