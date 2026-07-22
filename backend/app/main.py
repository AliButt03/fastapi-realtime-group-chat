import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from .api.routes.auth import router as auth_router
from .api.routes.groups import router as groups_router
from .api.routes.messages import router as messages_router
from .api.routes.oidc import router as oidc_router
from .core.config import Settings, get_settings
from .db.session import SessionLocal
from .websocket.manager import ConnectionManager
from .websocket.redis_subscriber import RedisSummarySubscriber
from .websocket.routes import router as websocket_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application from validated settings for runtime and test reuse."""

    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):  # type: ignore[no-untyped-def]
        # Tests use direct fake notifications. Runtime API instances each keep
        # one subscriber so committed summaries reach their local socket rooms.
        if app_settings.environment == "testing":
            yield
            return

        subscriber = RedisSummarySubscriber(
            redis_url=app_settings.celery_broker_url,
            channel=app_settings.redis_notification_channel,
            manager=application.state.websocket_manager,
            session_factory=SessionLocal,
        )
        subscriber_task = asyncio.create_task(subscriber.run())
        application.state.summary_subscriber = subscriber
        try:
            yield
        finally:
            subscriber.stop()
            await subscriber_task

    application = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        docs_url=f"{app_settings.api_v1_prefix}/docs",
        openapi_url=f"{app_settings.api_v1_prefix}/openapi.json",
        lifespan=lifespan,
    )
    application.state.websocket_manager = ConnectionManager()
    application.add_middleware(
        SessionMiddleware,
        secret_key=app_settings.oidc_session_secret_key,
        session_cookie="oidc_session",
        max_age=600,
        same_site="lax",
        https_only=app_settings.environment == "production",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in app_settings.cors_origins],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(
        auth_router,
        prefix=app_settings.api_v1_prefix,
    )
    application.include_router(
        oidc_router,
        prefix=app_settings.api_v1_prefix,
    )
    application.include_router(
        groups_router,
        prefix=app_settings.api_v1_prefix,
    )
    application.include_router(
        messages_router,
        prefix=app_settings.api_v1_prefix,
    )
    application.include_router(
        websocket_router,
        prefix=app_settings.api_v1_prefix,
    )

    @application.get("/health", tags=["system"])
    def health_check() -> dict[str, str]:
        return {"status": "ok", "environment": app_settings.environment}

    return application


app = create_app()
