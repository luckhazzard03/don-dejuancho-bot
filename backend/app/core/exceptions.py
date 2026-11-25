from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


class BusinessExceptionHandler:
    """Convierte excepciones de dominio en respuestas HTTP."""

    @staticmethod
    def resolve_status_code(
        exception: BusinessError,
    ) -> int:
        if isinstance(exception, AuthenticationError):
            return 401

        if isinstance(exception, AuthorizationError):
            return 403

        if isinstance(exception, NotFoundError):
            return 404

        if isinstance(exception, ConflictError):
            return 409

        if isinstance(exception, ValidationError):
            return 422

        return 400

    async def handle(
        self,
        request: Request,
        exception: BusinessError,
    ) -> JSONResponse:
        status_code = self.resolve_status_code(exception)

        headers = {
            "Cache-Control": "no-store",
        }

        if status_code == 401 and (
            "authorization" in request.headers
            or "x-internal-token" not in request.headers
        ):
            headers["WWW-Authenticate"] = "Bearer"

        if status_code == 401:
            message = "Credenciales invalidas o expiradas."
            details = {}
        elif status_code == 403:
            message = "No tiene permisos para esta operacion."
            details = {}
        else:
            message = exception.message
            details = exception.details

        return JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(
                {
                    "error": {
                        "code": exception.code,
                        "message": message,
                        "details": details,
                    }
                }
            ),
            headers=headers,
        )


def register_exception_handlers(app: FastAPI) -> None:
    handler = BusinessExceptionHandler()

    app.add_exception_handler(
        BusinessError,
        handler.handle,
    )
