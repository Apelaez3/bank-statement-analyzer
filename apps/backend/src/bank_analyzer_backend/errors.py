from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict


class ApiError(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: list[dict[str, str]] | None = None


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    error: ApiError


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ApiErrorResponse(
                error=ApiError(code="http_error", message=str(exc.detail))
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            {
                "loc": ".".join(str(location) for location in error["loc"]),
                "msg": str(error["msg"]),
                "type": str(error["type"]),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=ApiErrorResponse(
                error=ApiError(
                    code="validation_error", message="Request validation failed", details=details
                )
            ).model_dump(),
        )
