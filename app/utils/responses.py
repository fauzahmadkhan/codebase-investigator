from app.schemas import ApiEnvelope, ApiError


def success_response(data: object, status_code: int = 200, message: str = "Success.") -> ApiEnvelope:
    return ApiEnvelope(
        success=True,
        statusCode=status_code,
        message=message,
        data=data,
        error=None,
    )


def error_response(
    code: str,
    message: str,
    status_code: int,
    envelope_message: str | None = None,
) -> ApiEnvelope:
    return ApiEnvelope(
        success=False,
        statusCode=status_code,
        message=envelope_message or message,
        data=None,
        error=ApiError(code=code, message=message),
    )
