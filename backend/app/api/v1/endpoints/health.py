from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


class HealthService:
    """Verifica el estado básico de la aplicación."""

    def __init__(self, settings: Settings):
        self._settings = settings

    def check(self) -> dict:
        return {
            "status": "healthy",
            "service": self._settings.app_name,
            "version": self._settings.app_version,
        }


SettingsDep = Annotated[
    Settings,
    Depends(get_settings),
]


def get_health_service(
    settings: SettingsDep,
) -> HealthService:
    return HealthService(settings)


HealthServiceDep = Annotated[
    HealthService,
    Depends(get_health_service),
]


@router.get("")
def health_check(
    service: HealthServiceDep,
) -> dict:
    return service.check()
