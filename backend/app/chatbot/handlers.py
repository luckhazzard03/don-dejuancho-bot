from typing import Any
from uuid import UUID

from app.chatbot.builders.list_builder import ListBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.services.catalog_service import CatalogService


class CatalogHandler:
    """Navegacion del catalogo por WhatsApp."""

    PAGE_SIZE = 8

    def __init__(self, catalog: CatalogService) -> None:
        self._catalog = catalog

    def categories(
        self,
        restaurant_id: UUID,
        offset: int = 0,
    ) -> dict[str, Any]:
        if offset < 0:
            raise ValueError("Pagina invalida.")

        categories = self._catalog.list_categories(
            restaurant_id,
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
                    "Ver mas categorias",
                )
            )

        rows.append(("inicio", "Menu principal", ""))

        return ListBuilder.build(
            "Selecciona una categoria.",
            "Ver categorias",
            "Categorias",
            rows,
        )

    def products(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        offset: int = 0,
    ) -> dict[str, Any]:
        if offset < 0:
            raise ValueError("Pagina invalida.")

        products = self._catalog.list_products(
            restaurant_id,
            category_id,
            limit=self.PAGE_SIZE + 1,
            offset=offset,
        )

        rows = [
            (
                f"product:{product.id}",
                product.name[:24],
                (f"${product.price.amount:,.0f} COP - {product.description or ''}")[
                    :72
                ],
            )
            for product in products[: self.PAGE_SIZE]
        ]

        if len(products) > self.PAGE_SIZE:
            rows.append(
                (
                    f"products:{category_id}:{offset + self.PAGE_SIZE}",
                    "Siguiente pagina",
                    "Ver mas productos",
                )
            )

        rows.append(("menu", "Ver categorias", ""))

        return ListBuilder.build(
            "Selecciona el producto que deseas.",
            "Ver productos",
            "Productos",
            rows,
        )

    def product_detail(
        self,
        restaurant_id: UUID,
        product_id: UUID,
    ) -> dict[str, Any]:
        product = self._catalog.get_product(
            restaurant_id,
            product_id,
        )

        return TextBuilder.build(
            f"*{product.name}*\n\n"
            f"{product.description or ''}\n\n"
            f"Precio: ${product.price.amount:,.2f} COP"
        )
