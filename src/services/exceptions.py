
class ServiceError(Exception):
    """Base exception for service-layer errors."""


class EntityNotFoundError(ServiceError):
    """Raised when a required database entity does not exist."""


class ValidationError(ServiceError):
    """Raised when business rules are violated."""


class InvalidAnnotationError(ValidationError):
    """Raised when an annotation is invalid."""
