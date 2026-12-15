"""Shared domain and HTTP exceptions."""

from fastapi import HTTPException, status


class AppError(Exception):
    """Base application error."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class UnauthorizedError(HTTPException):
    """401 Unauthorized."""

    def __init__(self, detail: str = "Authentication required") -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ResourceNotFoundError(HTTPException):
    """404 Not Found (used for both missing and unauthorized resources to avoid ID enumeration)."""

    def __init__(self, detail: str = "Resource not found") -> None:
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class PayloadTooLargeError(HTTPException):
    """413 Payload Too Large."""

    def __init__(self, detail: str = "Uploaded file exceeds maximum allowed size") -> None:
        code = getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)
        super().__init__(status_code=code, detail=detail)


class UnsupportedMediaError(HTTPException):
    """415 Unsupported Media Type."""

    def __init__(self, detail: str = "Unsupported file format") -> None:
        super().__init__(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=detail)


class RateLimitExceededError(HTTPException):
    """429 Too Many Requests."""

    def __init__(self, detail: str = "Rate limit exceeded. Please try again shortly.") -> None:
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)
