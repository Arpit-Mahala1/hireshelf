"""FastAPI application factory."""

import logging

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.routers import applications, auth, candidates, conversations, jobs, reference

logger = logging.getLogger("hireshelf")
API_PREFIX = "/api/v1"

STATUS_CODES = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}
STATUS_MESSAGES = {
    404: "That does not exist.",
    405: "That method is not allowed here.",
}


def error_response(status: int, code: str, message: str, fields=None, headers=None) -> JSONResponse:
    body: dict = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    return JSONResponse({"error": body}, status_code=status, headers=headers)


def _field_errors(exc: RequestValidationError) -> list[dict[str, str]]:
    # Only the location and the validator's message are returned. The submitted value is not
    # echoed back, so a hostile payload never appears in a response.
    return [
        {
            "field": ".".join(str(part) for part in err["loc"] if part not in ("body", "query")),
            "message": str(err["msg"]).removeprefix("Value error, "),
        }
        for err in exc.errors()
    ]


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {}
        if exc.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if retry_after := getattr(exc, "retry_after", None):
            headers["Retry-After"] = str(retry_after)
        return error_response(exc.status_code, exc.code, exc.message, exc.fields, headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(
            422, "validation_error", "Some fields need fixing.", _field_errors(exc)
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = STATUS_CODES.get(exc.status_code, "error")
        message = STATUS_MESSAGES.get(exc.status_code, "The request could not be completed.")
        return error_response(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(500, "server_error", "Something went wrong on our side.")


def create_app() -> FastAPI:
    app = FastAPI(title="Hireshelf API", version="1.0.0", docs_url="/docs", redoc_url=None)
    register_error_handlers(app)

    # Added last runs first: headers wrap everything, including CORS preflights and 413s.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=False,  # tokens travel in a header, never in cookies
        max_age=600,
    )
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    health = APIRouter(tags=["health"])

    @health.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(health)
    api = APIRouter(prefix=API_PREFIX)
    for module in (auth, reference, candidates, jobs, applications, conversations):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
