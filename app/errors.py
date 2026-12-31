class DomainError(Exception):
    """Ошибка бизнес-правил с HTTP-статусом для роутера."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
