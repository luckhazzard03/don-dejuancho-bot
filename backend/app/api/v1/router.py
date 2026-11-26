from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    carts,
    categories,
    chatbot,
    conversations,
    customers,
    events,
    health,
    modifiers,
    notifications,
    orders,
    payments,
    products,
    webhooks,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(categories.router)
api_router.include_router(products.router)
api_router.include_router(modifiers.router)
api_router.include_router(customers.router)
api_router.include_router(carts.router)
api_router.include_router(orders.router)
api_router.include_router(payments.router)
api_router.include_router(conversations.router)
api_router.include_router(events.router)
api_router.include_router(notifications.router)
api_router.include_router(webhooks.router)
api_router.include_router(chatbot.router)
