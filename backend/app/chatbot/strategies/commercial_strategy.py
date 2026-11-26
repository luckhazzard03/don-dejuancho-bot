from typing import Any
from uuid import UUID

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.list_builder import ListBuilder
from app.chatbot.builders.receipt_builder import ReceiptBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.chatbot.commerce import ChatbotCommerce
from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse, ResponseFactory
from app.chatbot.strategies.base import ConversationStrategy
from app.chatbot.validators import ActionValidator
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.catalog_service import CatalogService


class CommercialStrategy(ConversationStrategy):
    """Flujo comercial transaccional del cliente."""

    PAGE_SIZE = 8

    def __init__(self, uow: UnitOfWork) -> None:
        self._catalog = CatalogService(uow)
        self._commerce = ChatbotCommerce(uow)

    @staticmethod
    def _response(
        conversation: ConversationSession,
        *messages: dict[str, Any],
    ) -> ChatbotResponse:
        return ChatbotResponse(
            conversation_id=conversation.id,
            state=conversation.state,
            messages=messages,
            requires_human=conversation.requires_human,
        )

    def _categories(
        self,
        conversation: ConversationSession,
        offset: int = 0,
    ) -> ChatbotResponse:
        categories = self._catalog.list_categories_in_transaction(
            conversation.restaurant_id,
            limit=self.PAGE_SIZE + 1,
            offset=offset,
        )

        rows = [
            (
                f"category:{category.id}",
                category.name[:24],
                (category.description or "")[:72],
            )
            for category in categories[: self.PAGE_SIZE]
        ]

        if len(categories) > self.PAGE_SIZE:
            rows.append(
                (
                    f"categories:{offset + self.PAGE_SIZE}",
                    "Siguiente pagina",
                    "",
                )
            )

        rows.append(("inicio", "Menu principal", ""))

        conversation.clear_context()
        conversation.change_state(ConversationState.SELECT_CATEGORY)

        return self._response(
            conversation,
            ListBuilder.build(
                "Selecciona una categoria.",
                "Ver categorias",
                "Categorias",
                rows,
            ),
        )

    def _products(
        self,
        conversation: ConversationSession,
        category_id: UUID,
        offset: int = 0,
    ) -> ChatbotResponse:
        products = self._catalog.list_products_in_transaction(
            conversation.restaurant_id,
            category_id,
            limit=self.PAGE_SIZE + 1,
            offset=offset,
        )

        rows = [
            (
                f"product:{product.id}",
                product.name[:24],
                f"${product.price.amount:,.2f} COP",
            )
            for product in products[: self.PAGE_SIZE]
        ]

        if len(products) > self.PAGE_SIZE:
            rows.append(
                (
                    f"products:{category_id}:{offset + self.PAGE_SIZE}",
                    "Siguiente pagina",
                    "",
                )
            )

        rows.append(("menu", "Ver categorias", ""))

        conversation.clear_context()
        conversation.update_context(category_id=str(category_id))
        conversation.change_state(ConversationState.SELECT_PRODUCT)

        return self._response(
            conversation,
            ListBuilder.build(
                "Selecciona un producto.",
                "Ver productos",
                "Productos",
                rows,
            ),
        )

    def _quantity(
        self,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        conversation.change_state(ConversationState.SELECT_QUANTITY)

        return self._response(
            conversation,
            TextBuilder.build(
                "Cuantas unidades deseas? Escribe una cantidad entre 1 y 100."
            ),
        )

    def _product(
        self,
        conversation: ConversationSession,
        product_id: UUID,
    ) -> ChatbotResponse:
        product = self._catalog.get_product_in_transaction(
            conversation.restaurant_id,
            product_id,
        )

        if str(product.category_id) != (conversation.get_context_value("category_id")):
            return self._response(
                conversation,
                TextBuilder.build("Selecciona un producto de la categoria actual."),
            )

        conversation.update_context(
            product_id=str(product.id),
            selections={},
            modifier_index=0,
        )

        options = self._commerce.modifier_options(
            conversation.restaurant_id,
            product.id,
        )

        detail = TextBuilder.build(
            f"*{product.name}*\n\n"
            f"{product.description or ''}\n\n"
            f"Precio: ${product.price.amount:,.2f} COP"
        )

        if not options:
            response = self._quantity(conversation)
        else:
            conversation.change_state(ConversationState.SELECT_MODIFIERS)
            response = self._modifiers(conversation)

        return self._response(
            conversation,
            detail,
            *response.messages,
        )

    def _modifiers(
        self,
        conversation: ConversationSession,
        offset: int = 0,
    ) -> ChatbotResponse:
        product_id = UUID(conversation.get_context_value("product_id"))

        options = self._commerce.modifier_options(
            conversation.restaurant_id,
            product_id,
        )

        index = conversation.get_context_value("modifier_index", 0)

        if index >= len(options):
            return self._quantity(conversation)

        option = options[index]

        selections = conversation.get_context_value("selections", {})

        selected = sum(
            selections.get(str(modifier.id), 0) for modifier in option.modifiers
        )

        rows = [
            (
                f"modifier:{modifier.id}",
                modifier.name[:24],
                f"+ ${modifier.extra_price.amount:,.2f} COP",
            )
            for modifier in option.modifiers[offset : offset + self.PAGE_SIZE]
        ]

        if len(option.modifiers) > offset + self.PAGE_SIZE:
            rows.append(
                (
                    f"modifiers:{offset + self.PAGE_SIZE}",
                    "Siguiente pagina",
                    "",
                )
            )

        rows.append(
            (
                "next_modifier",
                "Continuar",
                "Finalizar este grupo",
            )
        )

        return self._response(
            conversation,
            ListBuilder.build(
                f"{option.group.name}\n"
                f"Seleccionados: {selected}\n"
                f"Minimo: {option.group.min_select}\n"
                f"Maximo: {option.group.max_select}\n"
                "Selecciona un adicional o continua.",
                "Ver adicionales",
                "Adicionales",
                rows,
            ),
        )

    def _select_modifier(
        self,
        conversation: ConversationSession,
        command: str,
    ) -> ChatbotResponse:
        product_id = UUID(conversation.get_context_value("product_id"))

        options = self._commerce.modifier_options(
            conversation.restaurant_id,
            product_id,
        )

        index = conversation.get_context_value("modifier_index", 0)

        if index >= len(options):
            return self._quantity(conversation)

        option = options[index]

        selections = conversation.get_context_value("selections", {})

        selected = sum(
            selections.get(str(modifier.id), 0) for modifier in option.modifiers
        )

        if command == "next_modifier":
            if not (option.group.min_select <= selected <= option.group.max_select):
                return self._response(
                    conversation,
                    TextBuilder.build(
                        "Debes completar la seleccion de adicionales requerida."
                    ),
                )

            conversation.update_context(modifier_index=index + 1)

            return self._modifiers(conversation)

        modifier_id = ActionValidator.identifier(command.split(":", 1)[1])

        valid_ids = {modifier.id for modifier in option.modifiers}

        if modifier_id not in valid_ids or selected >= option.group.max_select:
            return self._response(
                conversation,
                TextBuilder.build("Adicional invalido o limite alcanzado."),
            )

        key = str(modifier_id)
        selections[key] = selections.get(key, 0) + 1

        conversation.update_context(selections=selections)

        return self._modifiers(conversation)

    def _cart(
        self,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        cart = self._commerce.get_cart(conversation)

        conversation.clear_context()
        conversation.change_state(ConversationState.CART_SUMMARY)

        return self._response(
            conversation,
            ReceiptBuilder.cart_summary(cart),
            ReceiptBuilder.cart_actions(cart),
        )

    def _add_product(
        self,
        conversation: ConversationSession,
        quantity: int,
    ) -> ChatbotResponse:
        product_id = UUID(conversation.get_context_value("product_id"))

        selections = tuple(
            (UUID(key), value)
            for key, value in conversation.get_context_value("selections", {}).items()
        )

        self._commerce.add_product(
            conversation,
            product_id,
            quantity,
            selections,
        )

        return self._cart(conversation)

    def process(
        self,
        message: IncomingMessage,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        if not conversation.can_automate:
            return self._response(conversation)

        command = message.command
        state = conversation.state

        if command in {"support", "asesor", "ayuda"}:
            conversation.request_human_support()

            return self._response(
                conversation,
                ResponseFactory.human_support(),
            )

        if command in {"inicio", "hola", "buenas", "principal"}:
            conversation.reset()

            return self._response(
                conversation,
                ResponseFactory.main_menu(),
            )

        if command == "menu":
            return self._categories(conversation)

        if command == "cart":
            return self._cart(conversation)

        if state == ConversationState.CART_SUMMARY:
            if command == "clear_cart":
                conversation.update_context(confirm_clear=True)
                return self._response(
                    conversation,
                    ButtonBuilder.build(
                        "Confirmas que deseas vaciar el carrito?",
                        [
                            ("confirm_clear", "Si, vaciar"),
                            ("cart", "Cancelar"),
                        ],
                    ),
                )

            if command == "confirm_clear":
                if not conversation.get_context_value("confirm_clear", False):
                    return self._cart(conversation)

                conversation.remove_context_value("confirm_clear")
                self._commerce.clear_cart(conversation)
                return self._cart(conversation)

        if command in {"checkout", "orders"}:
            return self._response(
                conversation,
                ResponseFactory.unavailable(),
            )

        if state == ConversationState.SELECT_CATEGORY:
            if command.startswith("categories:"):
                offset = ActionValidator.offset(command.split(":", 1)[1])
                return self._categories(conversation, offset)

            if command.startswith("category:"):
                category_id = ActionValidator.identifier(command.split(":", 1)[1])
                return self._products(conversation, category_id)

        if state == ConversationState.SELECT_PRODUCT:
            if command.startswith("products:"):
                _, identifier, page = command.split(":", 2)

                return self._products(
                    conversation,
                    ActionValidator.identifier(identifier),
                    ActionValidator.offset(page),
                )

            if command.startswith("product:"):
                product_id = ActionValidator.identifier(command.split(":", 1)[1])
                return self._product(conversation, product_id)

        if state == ConversationState.SELECT_MODIFIERS:
            if command.startswith("modifiers:"):
                return self._modifiers(
                    conversation,
                    ActionValidator.offset(command.split(":", 1)[1]),
                )

            if command.startswith("modifier:") or command == "next_modifier":
                return self._select_modifier(conversation, command)

        if state == ConversationState.SELECT_QUANTITY:
            try:
                quantity = ActionValidator.quantity(command)
            except ValueError:
                return self._quantity(conversation)

            return self._add_product(conversation, quantity)

        return self._response(
            conversation,
            TextBuilder.build("Selecciona una opcion valida o escribe inicio."),
        )
