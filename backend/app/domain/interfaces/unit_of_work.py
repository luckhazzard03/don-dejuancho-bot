from abc import ABC, abstractmethod
from types import TracebackType
from typing import Self

from app.domain.interfaces.cart_repository import CartRepository
from app.domain.interfaces.category_repository import CategoryRepository
from app.domain.interfaces.conversation_repository import ConversationRepository
from app.domain.interfaces.customer_repository import CustomerRepository
from app.domain.interfaces.event_repository import EventRepository
from app.domain.interfaces.modifier_repository import ModifierRepository
from app.domain.interfaces.order_repository import OrderRepository
from app.domain.interfaces.payment_repository import PaymentRepository
from app.domain.interfaces.product_repository import ProductRepository
from app.domain.interfaces.restaurant_repository import RestaurantRepository
from app.domain.interfaces.tenant_repository import TenantRepository
from app.domain.interfaces.user_repository import UserRepository


class UnitOfWork(ABC):
    """Contrato de transacciones de negocio."""

    tenants: TenantRepository
    restaurants: RestaurantRepository
    categories: CategoryRepository
    products: ProductRepository
    modifiers: ModifierRepository
    customers: CustomerRepository
    users: UserRepository
    carts: CartRepository
    orders: OrderRepository
    payments: PaymentRepository
    conversations: ConversationRepository
    events: EventRepository

    @abstractmethod
    def __enter__(self) -> Self:
        raise NotImplementedError

    @abstractmethod
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def commit(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def rollback(self) -> None:
        raise NotImplementedError
