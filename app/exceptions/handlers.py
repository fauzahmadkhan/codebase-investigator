from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.utils.responses import error_response


async def http_exception_handler(_request, exc: StarletteHTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    payload = error_response(
        code="http_error",
        message=detail,
        status_code=exc.status_code,
        envelope_message="Request failed.",
    ).model_dump()
    return JSONResponse(status_code=exc.status_code, content=payload)


async def validation_exception_handler(_request, exc: RequestValidationError):
    first_error = exc.errors()[0] if exc.errors() else {}
    message = str(first_error.get("msg", "Request validation failed."))
    payload = error_response(
        code="validation_error",
        message=message,
        status_code=422,
        envelope_message="Invalid request payload.",
    ).model_dump()
    return JSONResponse(status_code=422, content=payload)


async def unhandled_exception_handler(_request, _exc: Exception):
    payload = error_response(
        code="internal_error",
        message="Unexpected server error.",
        status_code=500,
        envelope_message="Unexpected server error.",
    ).model_dump()
    return JSONResponse(status_code=500, content=payload)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
