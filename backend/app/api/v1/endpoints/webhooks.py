import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from app.api.dependencies import UnitOfWorkDep
from app.core.config import Settings, get_settings
from app.integrations.webhook_validator import WebhookValidator
from app.integrations.whatsapp_normalizer import WhatsAppNormalizer
from app.services.whatsapp_webhook_service import WhatsAppWebhookService

router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"],
)

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_webhook_validator(
    settings: SettingsDep,
) -> WebhookValidator:
    if not settings.whatsapp_enabled:
        raise HTTPException(
            status_code=503,
            detail="Integracion no habilitada.",
        )

    return WebhookValidator(
        app_secret=settings.whatsapp_app_secret.get_secret_value(),
        verify_token=settings.whatsapp_verify_token.get_secret_value(),
    )


ValidatorDep = Annotated[
    WebhookValidator,
    Depends(get_webhook_validator),
]


@router.get(
    "/whatsapp",
    response_class=PlainTextResponse,
)
def verify_whatsapp(
    request: Request,
    validator: ValidatorDep,
) -> PlainTextResponse:
    params = request.query_params

    challenge = validator.verify_challenge(
        mode=params.get("hub.mode"),
        token=params.get("hub.verify_token"),
        challenge=params.get("hub.challenge"),
    )

    if challenge is None:
        raise HTTPException(
            status_code=403,
            detail="Verificacion rechazada.",
        )

    return PlainTextResponse(challenge)


@router.post("/whatsapp")
async def receive_whatsapp(
    request: Request,
    validator: ValidatorDep,
    settings: SettingsDep,
    uow: UnitOfWorkDep,
) -> dict[str, str | int]:
    signatures = request.headers.getlist("x-hub-signature-256")

    if len(signatures) != 1:
        raise HTTPException(
            status_code=403,
            detail="Firma invalida.",
        )

    body = bytearray()

    async for chunk in request.stream():
        if len(body) + len(chunk) > settings.whatsapp_webhook_max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Solicitud demasiado grande.",
            )

        body.extend(chunk)

    raw_body = bytes(body)

    if not validator.verify_signature(
        raw_body,
        signatures[0],
    ):
        raise HTTPException(
            status_code=403,
            detail="Firma invalida.",
        )

    normalizer = WhatsAppNormalizer(
        phone_number_id=settings.whatsapp_phone_number_id,
        business_account_id=settings.whatsapp_business_account_id,
    )

    try:
        payload = json.loads(raw_body)

        if not isinstance(payload, dict):
            raise TypeError("Formato invalido.")

        messages = normalizer.normalize(payload)
        receipts = normalizer.normalize_receipts(payload)

    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        OSError,
    ):
        raise HTTPException(
            status_code=400,
            detail="Contenido de webhook invalido.",
        ) from None

    service = WhatsAppWebhookService(
        uow=uow,
        normalizer=normalizer,
        business_slug=settings.business_slug,
    )

    received = (
        await run_in_threadpool(
            service.receive,
            payload,
        )
        if messages or receipts
        else 0
    )

    return {
        "status": "accepted",
        "received": received,
    }
