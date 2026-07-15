"""Custom exceptions for GhostForge AI backend."""

from typing import Optional

from app.core.constants import ErrorCode


class GhostForgeException(Exception):
    """Base exception class for GhostForge AI."""

    def __init__(
        self,
        detail: str,
        status_code: int = 500,
        error_code: Optional[ErrorCode] = None,
    ) -> None:
        """
        Initialize GhostForgeException.

        Args:
            detail: Error message detail
            status_code: HTTP status code
            error_code: Error code for tracking
        """
        self.detail = detail
        self.status_code = status_code
        self.error_code = error_code or ErrorCode.INTERNAL_ERROR
        super().__init__(self.detail)


class DatabaseException(GhostForgeException):
    """Raised when database operations fail."""

    def __init__(self, detail: str) -> None:
        """Initialize DatabaseException."""
        super().__init__(
            detail=detail,
            status_code=503,
            error_code=ErrorCode.DATABASE_ERROR,
        )


class RedisException(GhostForgeException):
    """Raised when Redis operations fail."""

    def __init__(self, detail: str) -> None:
        """Initialize RedisException."""
        super().__init__(
            detail=detail,
            status_code=503,
            error_code=ErrorCode.REDIS_ERROR,
        )


class QdrantException(GhostForgeException):
    """Raised when Qdrant operations fail."""

    def __init__(self, detail: str) -> None:
        """Initialize QdrantException."""
        super().__init__(
            detail=detail,
            status_code=503,
            error_code=ErrorCode.QDRANT_ERROR,
        )


class ValidationException(GhostForgeException):
    """Raised when input validation fails."""

    def __init__(self, detail: str) -> None:
        """Initialize ValidationException."""
        super().__init__(
            detail=detail,
            status_code=422,
            error_code=ErrorCode.VALIDATION_ERROR,
        )


class NotFoundException(GhostForgeException):
    """Raised when resource is not found."""

    def __init__(self, detail: str) -> None:
        """Initialize NotFoundException."""
        super().__init__(
            detail=detail,
            status_code=404,
            error_code=ErrorCode.NOT_FOUND,
        )


class UnauthorizedException(GhostForgeException):
    """Raised when user is not authorized."""

    def __init__(self, detail: str = "Unauthorized") -> None:
        """Initialize UnauthorizedException."""
        super().__init__(
            detail=detail,
            status_code=401,
            error_code=ErrorCode.UNAUTHORIZED,
        )
