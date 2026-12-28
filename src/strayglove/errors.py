"""Application errors, mapped to HTTP responses in main.py."""


class AppError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """404"""


class ConflictError(AppError):
    """409"""


class AssistantError(AppError):
    """502: the language model failed or returned something unusable."""
