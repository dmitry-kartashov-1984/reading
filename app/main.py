import asyncio
import contextlib
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.errors import DomainError
from app.routers import (
    admin_audit,
    admin_content,
    admin_metrics,
    admin_reports,
    admin_users,
    auth,
    catalog,
    testing,
)
from app.services.metrics import record_api_request
from app.services.outbox import drain_outbox_in_new_session

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
logger = logging.getLogger(__name__)


async def _outbox_worker(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    while not stop_event.is_set():
        try:
            result = await asyncio.to_thread(drain_outbox_in_new_session)
            if result.get("picked"):
                logger.info("Outbox: обработано событий %s", result)
        except Exception:  # pragma: no cover - защита фонового цикла
            logger.exception("Outbox: ошибка фонового воркера")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.outbox_poll_seconds)
        except TimeoutError:
            continue


@asynccontextmanager
async def _lifespan(_application: FastAPI):
    stop_event = asyncio.Event()
    task: asyncio.Task | None = None
    if get_settings().environment != "test":
        task = asyncio.create_task(_outbox_worker(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if task is not None:
            with contextlib.suppress(Exception):
                await task


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Спектр API",
        version="2.0.0",
        lifespan=_lifespan,
        description=(
            "Учебное веб-приложение: авторизация, управление главой и вопросами, "
            "поэтапное тестирование, выходной тест с таймером, результаты и аналитика."
        ),
    )

    if settings.cors_origin_list:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @application.middleware("http")
    async def request_metrics_middleware(request: Request, call_next):
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            if request.url.path.startswith("/api/"):
                route = request.scope.get("route")
                label = getattr(route, "path", request.url.path)
                record_api_request(
                    request.method,
                    str(label),
                    status_code,
                    (time.perf_counter() - started) * 1000,
                )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @application.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @application.exception_handler(IntegrityError)
    async def integrity_error_handler(_request: Request, _exc: IntegrityError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": "Операция нарушает ограничения целостности данных"},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", []) if part != "body")
            errors.append({"field": location, "message": error.get("msg", "Некорректное значение")})
        return JSONResponse(status_code=422, content={"detail": errors})

    for module in (
        auth,
        catalog,
        testing,
        admin_users,
        admin_content,
        admin_audit,
        admin_reports,
        admin_metrics,
    ):
        application.include_router(module.router)

    @application.get("/health", tags=["system"])
    def health() -> dict:
        return {"status": "ok", "app": settings.app_name}

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @application.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

        @application.get("/{path:path}", include_in_schema=False)
        def spa_fallback(path: str) -> FileResponse:
            if path.startswith("api/") or path == "api":
                return JSONResponse(status_code=404, content={"detail": "Маршрут API не найден"})
            return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
