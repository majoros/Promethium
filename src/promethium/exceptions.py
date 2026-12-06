import functools
import inspect
from typing import Callable, Optional, Type

from loguru import logger
from sqlalchemy.exc import IntegrityError, NoResultFound


class PromethiumError(Exception):
    """
    Base exception class for all Promethium errors.

    Use this for unknown or generic errors that don't fit into more specific categories.
    All other Promethium exceptions should inherit from this class.
    """

    log_level: str = "error"

    def __init__(self, message: str, object_name: str, **context):
        super().__init__(message)
        self.object_name = object_name
        self.context = context
        #self.code = ResponseCodes.UNKNOWN_ERROR

class PromethiumValueError(PromethiumError):

    def __init__(self, message: str, object_name: str, **context):
        super().__init__(message, object_name, **context)
        #self.code = ResponseCodes.VALUE_ERROR


class PromethiumNotFoundError(PromethiumError):
    """
    Raised when a requested resource does not exist.

    Use when:
    - Database query returns NoResultFound
    - Lookup by primary key or unique field fails
    - A related resource is missing (e.g. the tank an order points at)
    """

    log_level: str = "warning"


class PromethiumDuplicateError(PromethiumError):
    """
    Raised when attempting to create a resource that already exists.

    Use when:
    - Database unique constraint violation
    - A resource with the same identifier already exists
    """


class PromethiumInvalidError(PromethiumError):
    """
    Raised when input data fails a business rule.

    Use when:
    - Business logic validation fails (e.g. below the minimum delivery size)
    - Parameters are semantically incorrect (e.g. a tank that is not the customer's)

    Note: schema validation errors are raised by pydantic / FastAPI, not here.
    """


class PromethiumInvalidStateError(PromethiumError):
    """
    Raised when an operation is not valid in the resource's current state.

    Use when:
    - A status transition is not allowed (e.g. completing a cancelled order)
    - A paid or void invoice is modified
    """


class PromethiumConflictError(PromethiumError):
    """
    Raised when a change conflicts with other data.

    Use when:
    - A foreign key constraint blocks a delete (e.g. a customer that has orders)
    - Concurrent modifications collide
    """


class PromethiumAuthError(PromethiumError):
    """
    Raised when authentication fails.

    Use when:
    - Email or password is wrong
    - The account is disabled
    """

    log_level: str = "warning"


class PromethiumForbiddenError(PromethiumError):
    """
    Raised when an authenticated user lacks permission for an action.
    """

    log_level: str = "warning"


# Postgres SQLSTATE codes -> (exception class, message template). "{}" is the object name.
exception_by_code_mapper: dict[str, tuple[type[PromethiumError], str]] = {
    "23505": (PromethiumDuplicateError, "A {} with those values already exists."),
    "23503": (PromethiumConflictError, "The {} is referenced by other records."),
    "23502": (PromethiumInvalidError, "The {} is missing a required value."),
    "23514": (PromethiumInvalidError, "The {} failed a database check constraint."),
}

# Python exception types -> (exception class, message template). Order matters: first match wins.
exception_by_type_mapper: dict[type[Exception], tuple[type[PromethiumError], str]] = {
    NoResultFound: (PromethiumNotFoundError, "The requested {} was not found."),
    IntegrityError: (PromethiumConflictError, "The {} violates a database constraint."),
}


def _refine_integrity_error(err: IntegrityError) -> tuple[type[PromethiumError], str] | None:
    """
    SQLite has no SQLSTATE codes, so classify its IntegrityError by message text.
    """
    text = str(getattr(err, "orig", err))
    if "UNIQUE constraint failed" in text:
        return exception_by_code_mapper["23505"]
    if "FOREIGN KEY constraint failed" in text:
        return exception_by_code_mapper["23503"]
    if "NOT NULL constraint failed" in text:
        return exception_by_code_mapper["23502"]
    if "CHECK constraint failed" in text:
        return exception_by_code_mapper["23514"]
    return None


def error_refinement(err: Exception) -> tuple[type[PromethiumError], str, str]:
    """
    Safely extracts error information and maps to the appropriate PromethiumError type.
    Always returns a valid tuple, never raises an exception.
    """
    try:
        # Postgres error codes
        orig = getattr(err, "orig", None)
        code = getattr(orig, "pgcode", None) if orig is not None else None
        if code and code in exception_by_code_mapper:
            e, msg = exception_by_code_mapper[code]
            return e, msg, str(err)

        if isinstance(err, IntegrityError):
            refined = _refine_integrity_error(err)
            if refined is not None:
                return refined[0], refined[1], str(err)

        # Known exception types; isinstance preserves subclasses
        for exc_cls, (e, msg) in exception_by_type_mapper.items():
            if isinstance(err, exc_cls):
                return e, msg, str(err)

    except Exception as refinement_err:
        logger.warning(f"Error during error refinement: {refinement_err}")

    return PromethiumError, "An unknown error occurred with {}.", str(err)


def error_handler_factory(
    *exceptions: Type[Exception],
    object_name: Optional[str] = None,
) -> Callable:
    """
    Decorator for refining low-level exceptions into Promethium exceptions.

    Wraps an async method. When one of ``exceptions`` escapes, the session on
    ``self.db`` (if any) is rolled back so the caller can keep using it, and a
    PromethiumError subclass chosen by ``error_refinement`` is raised instead,
    carrying the call arguments and the original error in its context.
    PromethiumError subclasses pass through untouched.
    """

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except PromethiumError:
                raise
            except exceptions as err:
                safe_object_name = object_name or "unknown"

                db = getattr(args[0], "db", None) if args else None
                if db is not None and hasattr(db, "rollback"):
                    try:
                        await db.rollback()
                    except Exception as rollback_err:
                        logger.warning(f"Rollback after error failed: {rollback_err}")

                try:
                    bound = inspect.signature(func).bind(*args, **kwargs)
                    bound.apply_defaults()
                    ctx = {k: v for k, v in bound.arguments.items() if k not in ("self", "cls")}
                except Exception as bind_err:
                    logger.warning(f"Failed to bind function arguments for context: {bind_err}")
                    ctx = {}

                pm_err, message, original_error = error_refinement(err)
                ctx["original_error"] = original_error
                message = message.format(object_name or "resource")

                logger.debug(f"{message}: {original_error}")
                raise pm_err(message=message, object_name=safe_object_name, **ctx) from err

        return wrapper

    return decorator
