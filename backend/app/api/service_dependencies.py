from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.api.dependencies import UnitOfWorkDep
from app.core.authentication.password_hasher import PasswordHasher
from app.core.authentication.token_manager import TokenManager
from app.core.security import get_token_manager
from app.services.auth_service import AuthService
from app.services.cart_service import CartService
from app.services.catalog_service import CatalogService
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService
from app.services.event_service import EventService
from app.services.modifier_service import ModifierService
from app.services.notification_service import NotificationService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.tenant_service import TenantService


@lru_cache(maxsize=1)
def get_password_hasher() -> PasswordHasher:
    return PasswordHasher()


def get_auth_service(
    uow: UnitOfWorkDep,
    hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    token_manager: Annotated[TokenManager, Depends(get_token_manager)],
) -> AuthService:
    return AuthService(uow, hasher, token_manager)


def get_catalog_service(
    uow: UnitOfWorkDep,
) -> CatalogService:
    return CatalogService(uow)


def get_modifier_service(
    uow: UnitOfWorkDep,
) -> ModifierService:
    return ModifierService(uow)


def get_customer_service(
    uow: UnitOfWorkDep,
) -> CustomerService:
    return CustomerService(uow)


def get_cart_service(
    uow: UnitOfWorkDep,
) -> CartService:
    return CartService(uow)


def get_order_service(
    uow: UnitOfWorkDep,
) -> OrderService:
    return OrderService(uow)


def get_payment_service(
    uow: UnitOfWorkDep,
) -> PaymentService:
    return PaymentService(uow)


def get_conversation_service(
    uow: UnitOfWorkDep,
) -> ConversationService:
    return ConversationService(uow)


def get_event_service(
    uow: UnitOfWorkDep,
) -> EventService:
    return EventService(uow)


def get_notification_service(
    uow: UnitOfWorkDep,
) -> NotificationService:
    return NotificationService(uow)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]

CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]

ModifierServiceDep = Annotated[ModifierService, Depends(get_modifier_service)]

CustomerServiceDep = Annotated[CustomerService, Depends(get_customer_service)]

CartServiceDep = Annotated[CartService, Depends(get_cart_service)]

OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]

PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]

ConversationServiceDep = Annotated[
    ConversationService, Depends(get_conversation_service)
]

EventServiceDep = Annotated[EventService, Depends(get_event_service)]

NotificationServiceDep = Annotated[
    NotificationService, Depends(get_notification_service)
]



def get_tenant_service(
    uow: UnitOfWorkDep,
) -> TenantService:
    return TenantService(uow)


TenantServiceDep = Annotated[
    TenantService, Depends(get_tenant_service)
]
