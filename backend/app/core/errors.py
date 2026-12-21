"""Domain errors, translated to HTTP responses in app.main."""


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class AuthenticationError(AppError):
    status_code = 401
    code = "not_authenticated"


class PermissionDenied(AppError):
    status_code = 403
    code = "forbidden"


class SecurityBlocked(AppError):
    status_code = 403
    code = "security_blocked"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class Expired(AppError):
    status_code = 410
    code = "expired"


class ServiceUnavailable(AppError):
    status_code = 503
    code = "service_unavailable"


class InvalidAction(AppError):
    status_code = 422
    code = "invalid_action"
