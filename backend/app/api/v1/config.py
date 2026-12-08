from fastapi import APIRouter
from app.core.config import settings
from app.providers.factory import ai_provider_factory
from app.sandbox.runner import sandbox_manager
from app.schemas.analytics import SystemConfigStatus

router = APIRouter()


@router.get("/config/status", response_model=SystemConfigStatus)
def get_system_config_status():
    db_type = "postgresql" if "postgresql" in settings.DATABASE_URL else "sqlite"
    sandbox_info = sandbox_manager.get_effective_status()
    providers = ai_provider_factory.get_provider_status()

    return SystemConfigStatus(
        app_env=settings.APP_ENV,
        database_type=db_type,
        sandbox_mode=sandbox_info["sandbox_mode"],
        docker_available=sandbox_info["docker_available"],
        isolation_level=sandbox_info["isolation_level"],
        sandbox_warning=sandbox_info["sandbox_warning"],
        providers=providers,
    )
