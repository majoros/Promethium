import functools
import inspect
from datetime import UTC, datetime
from typing import Callable, Optional, Type

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from loguru import logger
from sqlalchemy.exc import IntegrityError, NoResultFound
from starlette.responses import JSONResponse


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
                    ctx = {k: v for k, v in bound.arguments.items() if k not in ("self", "cls") and "password" not in k}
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


# -----------------------------
# HTTP responses
# -----------------------------
# HTTP status for each error class. Subclasses fall back to the nearest listed base.
HTTP_STATUS_BY_ERROR: dict[type[PromethiumError], int] = {
    PromethiumNotFoundError: 404,
    PromethiumDuplicateError: 409,
    PromethiumConflictError: 409,
    PromethiumInvalidStateError: 409,
    PromethiumInvalidError: 400,
    PromethiumValueError: 400,
    PromethiumAuthError: 401,
    PromethiumForbiddenError: 403,
    PromethiumError: 500,
}


def http_status_for(exc: PromethiumError) -> int:
    for cls in type(exc).__mro__:
        if cls in HTTP_STATUS_BY_ERROR:
            return HTTP_STATUS_BY_ERROR[cls]
    return 500


def _error_body(status_code: int, message: str, errors: list[dict], debug=None) -> dict:
    """Same shape as schemas.PromethiumResponse, built by hand to avoid a circular import."""
    return {
        "status": "ERROR",
        "code": status_code,
        "message": message,
        "data": None,
        "errors": errors,
        "debug": debug,
        "context": {},
        "meta": {
            "total_row_count": -1,
            "timestamp": datetime.now(UTC).isoformat(),
            "api_version": "v1",
        },
    }


async def promethium_error_handler(request: Request, exc: PromethiumError) -> JSONResponse:
    status_code = http_status_for(exc)
    log = getattr(logger, getattr(exc, "log_level", "error"), logger.error)
    log(
        "{} on {} {}: {} (cause={!r})",
        type(exc).__name__, request.method, request.url.path, str(exc), exc.__cause__,
    )
    object_name = getattr(exc, "object_name", None) or "unknown"
    # Lazy import: configs/utils.py and schemas/base.py import this module.
    from . import cfg

    # The cause can carry SQL parameters (password hashes), so only debug mode exposes it.
    debug = str(exc.__cause__) if exc.__cause__ and cfg.env.DEBUG else None
    return JSONResponse(
        status_code=status_code,
        content=_error_body(
            status_code,
            str(exc),
            [{"field": object_name, "label": type(exc).__name__, "message": str(exc)}],
            debug=debug,
        ),
    )


async def request_validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = []
    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", ()) if part not in ("body", "query", "path")]
        errors.append(
            {
                "field": ".".join(loc) or "request",
                "label": "Validation Error",
                "message": err.get("msg", "Invalid value"),
            }
        )
    logger.warning("Validation failed on {} {}: {}", request.method, request.url.path, errors)
    return JSONResponse(
        status_code=422,
        content=_error_body(422, "Request validation failed.", errors),
    )


def register_common_handlers(app: FastAPI) -> None:
    """Attach the JSON error handlers to a FastAPI app."""

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return await request_validation_error_handler(request, exc)

    @app.exception_handler(PromethiumError)
    async def pm_error_handler(request: Request, exc: PromethiumError):
        return await promethium_error_handler(request, exc)

    @app.exception_handler(Exception)
    async def catch_all_exception_handler(request: Request, exc: Exception):
        """Catch-all so the API always answers with JSON and never a bare traceback."""
        # Lazy import: configs/utils.py and schemas/base.py import this module.
        from . import cfg

        logger.opt(exception=exc).critical("Unhandled exception in API: {}: {}", type(exc).__name__, str(exc))
        return JSONResponse(
            status_code=500,
            content=_error_body(
                500,
                "An unexpected internal error occurred.",
                [{"field": "unknown", "label": "Error", "message": "An unexpected error occurred"}],
                debug=f"{type(exc).__name__}: {exc}" if cfg.env.DEBUG else None,
            ),
        )
