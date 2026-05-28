from typing import Any, Optional

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse

from constatns import ErrorCode
from schemas.error import ErrorDetail, ErrorResponse


def raise_error(
    code: ErrorCode,
    message: str,
    field: Optional[str] = None,
    details: Optional[Any] = None,
    http_status: int = status.HTTP_400_BAD_REQUEST,
) -> None:
    """
    Поднять структурированную ошибку для API.

    Пример:
        raise_error(
            code=ErrorCode.WEAK_PASSWORD,
            message="Пароль слишком слабый",
            field="password",
            details={"requirements": {"min_length": 8}}
        )
    """
    error_response = ErrorResponse(
        error=ErrorDetail(code=code.value, message=message, field=field, details=details)
    )
    raise HTTPException(status_code=http_status, detail=error_response.dict())


def format_validation_error(errors: list) -> dict:
    """
    Форматирует Pydantic validation errors в наш стандартный формат.
    """
    return {
        "error": {
            "code": ErrorCode.VALIDATION_ERROR.value,
            "message": "Ошибка валидации данных",
            "details": errors,
        }
    }


# Глобальный обработчик для FastAPI (добавить в main.py)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    """Обработчик HTTP исключений с нашим форматом"""
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)

    # Обёртка для старых ошибок
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": ErrorCode.UNKNOWN_ERROR.value,
                "message": str(exc.detail) if exc.detail else "Произошла ошибка",
            }
        },
    )
