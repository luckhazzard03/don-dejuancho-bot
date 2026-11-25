from pydantic import BaseModel, ConfigDict


class RequestSchema(BaseModel):
    """Contrato base para solicitudes HTTP."""

    model_config = ConfigDict(
        extra="forbid",
    )


class ResponseSchema(BaseModel):
    """Contrato base para respuestas HTTP."""

    model_config = ConfigDict(
        from_attributes=True,
    )
