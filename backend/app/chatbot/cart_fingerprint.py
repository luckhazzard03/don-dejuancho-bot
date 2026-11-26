import hashlib
import json

from app.domain.entities.cart import Cart


class CartFingerprint:
    """Huella determinista del contenido comercial."""

    @staticmethod
    def calculate(cart: Cart) -> str:
        payload = {
            "cart_id": str(cart.id),
            "customer_id": str(cart.customer_id),
            "restaurant_id": str(cart.restaurant_id),
            "subtotal": str(cart.subtotal.amount),
            "notes": cart.notes,
            "items": [
                {
                    "id": str(item.id),
                    "product_id": str(item.product_id),
                    "name": item.product_name,
                    "quantity": item.quantity,
                    "unit_price": str(item.unit_price.amount),
                    "notes": item.notes,
                    "modifiers": [
                        {
                            "id": str(modifier.modifier_id),
                            "name": modifier.name,
                            "quantity": modifier.quantity,
                            "price": str(modifier.unit_price.amount),
                        }
                        for modifier in sorted(
                            item.modifiers,
                            key=lambda value: str(value.modifier_id),
                        )
                    ],
                }
                for item in sorted(
                    cart.items,
                    key=lambda value: str(value.id),
                )
            ],
        }

        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

        return hashlib.sha256(encoded).hexdigest()
