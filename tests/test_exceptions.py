"""Error hierarchy, refinement of database errors and the JSON error responses."""

import json
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError, NoResultFound, OperationalError, SQLAlchemyError
from starlette.requests import Request

from promethium import cfg, exceptions as exp


def integrity_error(message: str = "", pgcode: str | None = None) -> IntegrityError:
    orig = SimpleNamespace(pgcode=pgcode) if pgcode else Exception(message)
    return IntegrityError("INSERT ...", {}, orig)


class TestHttpStatus:
    @pytest.mark.parametrize(
        "error, status",
        [
            (exp.PromethiumNotFoundError, 404),
            (exp.PromethiumDuplicateError, 409),
            (exp.PromethiumConflictError, 409),
            (exp.PromethiumInvalidStateError, 409),
            (exp.PromethiumInvalidError, 400),
            (exp.PromethiumValueError, 400),
            (exp.PromethiumAuthError, 401),
            (exp.PromethiumForbiddenError, 403),
            (exp.PromethiumError, 500),
        ],
    )
    def test_each_class_maps_to_a_status(self, error, status):
        assert exp.http_status_for(error("m", "Thing")) == status

    def test_subclasses_inherit_their_parent_status(self):
        class CustomNotFound(exp.PromethiumNotFoundError):
            pass

        assert exp.http_status_for(CustomNotFound("m", "Thing")) == 404

    def test_error_carries_object_name_and_context(self):
        err = exp.PromethiumInvalidError("bad", "Order", pid="x")
        assert str(err) == "bad"
        assert err.object_name == "Order"
        assert err.context == {"pid": "x"}
        assert err.log_level == "error"
        assert exp.PromethiumNotFoundError("m", "o").log_level == "warning"


class TestErrorRefinement:
    def test_no_result_found_is_not_found(self):
        cls, msg, original = exp.error_refinement(NoResultFound("none"))
        assert cls is exp.PromethiumNotFoundError
        assert "{}" in msg
        assert original == "none"

    def test_postgres_unique_violation_is_duplicate(self):
        cls, _, _ = exp.error_refinement(integrity_error(pgcode="23505"))
        assert cls is exp.PromethiumDuplicateError

    def test_postgres_foreign_key_violation_is_conflict(self):
        cls, _, _ = exp.error_refinement(integrity_error(pgcode="23503"))
        assert cls is exp.PromethiumConflictError

    def test_postgres_not_null_and_check_are_invalid(self):
        assert exp.error_refinement(integrity_error(pgcode="23502"))[0] is exp.PromethiumInvalidError
        assert exp.error_refinement(integrity_error(pgcode="23514"))[0] is exp.PromethiumInvalidError

    @pytest.mark.parametrize(
        "text, expected",
        [
            ("UNIQUE constraint failed: users.email", exp.PromethiumDuplicateError),
            ("FOREIGN KEY constraint failed", exp.PromethiumConflictError),
            ("NOT NULL constraint failed: users.email", exp.PromethiumInvalidError),
            ("CHECK constraint failed: tank_capacity_positive_chk_1", exp.PromethiumInvalidError),
        ],
    )
    def test_sqlite_messages_are_classified(self, text, expected):
        assert exp.error_refinement(integrity_error(text))[0] is expected

    def test_unrecognised_integrity_error_is_conflict(self):
        assert exp.error_refinement(integrity_error("something else"))[0] is exp.PromethiumConflictError

    def test_unknown_errors_fall_back_to_base(self):
        cls, msg, _ = exp.error_refinement(RuntimeError("boom"))
        assert cls is exp.PromethiumError
        assert "unknown" in msg


class Service:
    """Minimal object with a ``db`` so the decorator has something to roll back."""

    object_name = "Widget"

    def __init__(self, db):
        self.db = db

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @err
    async def missing(self, pid: str, flag: bool = True):
        raise NoResultFound("no row")

    @err
    async def duplicate(self):
        raise integrity_error("UNIQUE constraint failed: widgets.name")

    @err
    async def passthrough(self):
        raise exp.PromethiumForbiddenError("nope", "Widget")

    @err
    async def unrelated(self):
        raise ValueError("not a database problem")

    @err
    async def fine(self, value):
        return value * 2


class TestErrorHandlerFactory:
    async def test_refines_and_records_call_arguments(self, db):
        with pytest.raises(exp.PromethiumNotFoundError) as info:
            await Service(db).missing("abc")
        err = info.value
        assert err.object_name == "Widget"
        assert str(err) == "The requested Widget was not found."
        assert err.context["pid"] == "abc"
        assert err.context["flag"] is True
        assert err.context["original_error"] == "no row"
        assert isinstance(err.__cause__, NoResultFound)

    async def test_integrity_error_becomes_duplicate(self, db):
        with pytest.raises(exp.PromethiumDuplicateError):
            await Service(db).duplicate()

    async def test_promethium_errors_pass_through_unchanged(self, db):
        with pytest.raises(exp.PromethiumForbiddenError) as info:
            await Service(db).passthrough()
        assert str(info.value) == "nope"

    async def test_other_exceptions_are_not_swallowed(self, db):
        with pytest.raises(ValueError):
            await Service(db).unrelated()

    async def test_successful_calls_return_normally(self, db):
        assert await Service(db).fine(21) == 42

    async def test_session_is_usable_after_a_handled_error(self, db, build):
        service = Service(db)
        with pytest.raises(exp.PromethiumNotFoundError):
            await service.missing("abc")
        # The decorator rolled the session back; a real write still works afterwards.
        truck = await build.truck()
        assert truck.pid is not None

    def test_preserves_function_metadata(self):
        assert Service.fine.__name__ == "fine"


def make_request(method: str = "GET", path: str = "/api/v1/test") -> Request:
    return Request({"type": "http", "method": method, "path": path, "headers": [], "query_string": b""})


class TestErrorResponses:
    def test_error_body_shape(self):
        body = exp._error_body(404, "missing", [{"field": "a", "label": "b", "message": "c"}], debug="d")
        assert body["status"] == "ERROR"
        assert body["code"] == 404
        assert body["data"] is None
        assert body["errors"][0]["field"] == "a"
        assert body["debug"] == "d"
        assert body["meta"]["api_version"] == "v1"
        assert body["meta"]["total_row_count"] == -1

    async def test_promethium_error_handler(self):
        err = exp.PromethiumInvalidStateError("Order is DELIVERED.", "DeliveryOrder")
        response = await exp.promethium_error_handler(make_request(), err)
        assert response.status_code == 409
        body = json.loads(response.body)
        assert body["message"] == "Order is DELIVERED."
        assert body["errors"] == [
            {"field": "DeliveryOrder", "label": "PromethiumInvalidStateError", "message": "Order is DELIVERED."}
        ]
        assert body["debug"] is None

    async def test_handler_includes_cause_as_debug(self, monkeypatch):
        monkeypatch.setattr(cfg.env, "DEBUG", True)
        err = exp.PromethiumNotFoundError("gone", "Tank")
        err.__cause__ = NoResultFound("no row")
        response = await exp.promethium_error_handler(make_request(), err)
        assert response.status_code == 404
        assert json.loads(response.body)["debug"] == "no row"

    async def test_handler_hides_cause_without_debug(self, monkeypatch):
        monkeypatch.setattr(cfg.env, "DEBUG", False)
        err = exp.PromethiumNotFoundError("gone", "Tank")
        err.__cause__ = NoResultFound("no row")
        response = await exp.promethium_error_handler(make_request(), err)
        assert json.loads(response.body)["debug"] is None

    async def test_request_validation_handler_flattens_locations(self):
        from fastapi.exceptions import RequestValidationError

        err = RequestValidationError(
            [
                {"loc": ("body", "requested_gallons"), "msg": "Input should be greater than 0", "type": "x"},
                {"loc": ("query", "pid"), "msg": "Invalid UUID", "type": "x"},
            ]
        )
        response = await exp.request_validation_error_handler(make_request("POST"), err)
        assert response.status_code == 422
        body = json.loads(response.body)
        assert [e["field"] for e in body["errors"]] == ["requested_gallons", "pid"]
        assert body["errors"][0]["label"] == "Validation Error"

    def test_operational_errors_are_sqlalchemy_errors(self):
        # Guard against the decorator's exception tuple drifting away from the driver errors.
        assert issubclass(OperationalError, SQLAlchemyError)
