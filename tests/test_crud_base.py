"""Generic CRUD layer against the real database: reads, writes and search."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import NoResultFound

from promethium import schemas as s
from promethium.database import crud as c


class TestReadWrite:
    async def test_create_assigns_pid_and_timestamps(self, db):
        truck = await c.trucks.create(db, s.TruckCreate(truck_number="T-01", capacity_gallons=Decimal("2800.00")))
        assert isinstance(truck.pid, uuid.UUID)
        assert truck.created_at is not None
        assert truck.updated_at is not None
        assert truck.capacity_gallons == Decimal("2800.00")
        assert truck.enabled is True

    async def test_get_by_pid(self, db, build):
        truck = await build.truck()
        found = await c.trucks.get_by_pid(db, truck.pid)
        assert found.pid == truck.pid
        assert found.truck_number == truck.truck_number

    async def test_get_by_pid_missing_raises(self, db):
        with pytest.raises(NoResultFound):
            await c.trucks.get_by_pid(db, uuid.uuid4())

    async def test_get_multiple_and_get_all(self, db, build):
        trucks = [await build.truck() for _ in range(3)]
        some = await c.trucks.get_multiple(db, [trucks[0].pid, trucks[2].pid])
        assert {t.pid for t in some} == {trucks[0].pid, trucks[2].pid}
        assert await c.trucks.get_multiple(db, []) == []
        assert len(await c.trucks.get_all(db)) == 3

    async def test_update_with_schema_only_touches_set_fields(self, db, build):
        truck = await build.truck(make="International", model="MV607")
        updated = await c.trucks.update(db, pid=truck.pid, obj_in=s.TruckUpdate(model="HV"))
        assert updated.model == "HV"
        assert updated.make == "International"
        assert updated.updated_at >= truck.updated_at

    async def test_update_with_dict_ignores_unknown_keys(self, db, build):
        truck = await build.truck()
        updated = await c.trucks.update(db, pid=truck.pid, obj_in={"notes": "serviced", "bogus": 1})
        assert updated.notes == "serviced"

    async def test_update_missing_raises_key_error(self, db):
        with pytest.raises(KeyError):
            await c.trucks.update(db, pid=uuid.uuid4(), obj_in={"notes": "x"})

    async def test_delete_reports_whether_a_row_went_away(self, db, build):
        truck = await build.truck()
        assert await c.trucks.delete(db, truck.pid) is True
        assert await c.trucks.delete(db, truck.pid) is False
        with pytest.raises(NoResultFound):
            await c.trucks.get_by_pid(db, truck.pid)

    async def test_create_without_commit_is_visible_in_session(self, db):
        truck = await c.trucks.create(
            db, s.TruckCreate(truck_number="T-77", capacity_gallons=Decimal("100.00")), commit=False
        )
        assert (await c.trucks.get_by_pid(db, truck.pid)).truck_number == "T-77"
        await db.rollback()
        with pytest.raises(NoResultFound):
            await c.trucks.get_by_pid(db, truck.pid)


class TestSearch:
    @pytest.fixture
    async def people(self, build):
        admin = await build.user(s.UserRoles.ADMIN, first_name="Alice", last_name="Anders", email="alice@x.com")
        dispatcher = await build.user(s.UserRoles.DISPATCHER, first_name="Dana", last_name="Dixon", email="dana@x.com")
        driver = await build.driver(first_name="Mike", last_name="Morgan", email="mike@x.com", hire_date=date(2019, 3, 11))
        retired = await build.driver(first_name="Zed", last_name="Zimmer", email="zed@x.com", enabled=False,
                                     hire_date=date(2010, 1, 1))
        return admin, dispatcher, driver, retired

    async def test_default_sort_and_total(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions())
        assert total == 4
        assert [u.last_name for u in rows] == ["Anders", "Dixon", "Morgan", "Zimmer"]

    async def test_pagination(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(start=1, size=2))
        assert total == 4
        assert [u.last_name for u in rows] == ["Dixon", "Morgan"]

    async def test_size_minus_one_returns_everything(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(size=-1))
        assert total == 4 and len(rows) == 4

    async def test_explicit_sorting_descending(self, db, people):
        _, rows = await c.users.basic_search(db, s.UserSearchOptions(sorting=[{"id": "first_name", "desc": True}]))
        assert [u.first_name for u in rows] == ["Zed", "Mike", "Dana", "Alice"]

    async def test_unknown_sort_column_falls_back_to_default(self, db, people):
        _, rows = await c.users.basic_search(db, s.UserSearchOptions(sorting=[{"id": "nope", "desc": True}]))
        assert rows[0].last_name == "Anders"

    async def test_string_filter_is_case_insensitive_substring(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "last_name", "value": "mor"}]))
        assert total == 1 and rows[0].last_name == "Morgan"

    async def test_string_filter_with_list_is_exact_in(self, db, people):
        _, rows = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "email", "value": ["alice@x.com", "dana@x.com"]}])
        )
        assert {u.email for u in rows} == {"alice@x.com", "dana@x.com"}

    async def test_enum_filter(self, db, people):
        _, rows = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "role", "value": "DRIVER"}]))
        assert {u.role for u in rows} == {s.UserRoles.DRIVER}
        _, rows = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "role", "value": ["ADMIN", "DISPATCHER"]}])
        )
        assert {u.role for u in rows} == {s.UserRoles.ADMIN, s.UserRoles.DISPATCHER}

    async def test_boolean_filter(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "enabled", "value": False}]))
        assert total == 1 and rows[0].first_name == "Zed"
        total, _ = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "enabled", "value": "true"}]))
        assert total == 3

    async def test_uuid_filter(self, db, people):
        admin = people[0]
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "pid", "value": str(admin.pid)}]))
        assert total == 1 and rows[0].pid == admin.pid
        total, _ = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "pid", "value": [str(admin.pid), str(people[1].pid)]}])
        )
        assert total == 2

    async def test_date_range_filter(self, db, people):
        total, rows = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "hire_date", "value": ["2015-01-01", "2020-01-01"]}])
        )
        assert total == 1 and rows[0].first_name == "Mike"
        total, _ = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "hire_date", "value": [None, "2015-01-01"]}])
        )
        assert total == 1
        total, _ = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "hire_date", "value": ["2000-01-01", None]}])
        )
        assert total == 2  # admins and dispatchers have no hire date

    async def test_datetime_range_filter(self, db, people):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        total, _ = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "created_at", "value": [yesterday, tomorrow]}])
        )
        assert total == 4
        total, _ = await c.users.basic_search(
            db, s.UserSearchOptions(filters=[{"id": "created_at", "value": [tomorrow, None]}])
        )
        assert total == 0

    async def test_integer_filter(self, db, build):
        await build.truck(model_year=2019)
        await build.truck(model_year=2022)
        total, rows = await c.trucks.basic_search(db, s.TruckSearchOptions(filters=[{"id": "model_year", "value": "2022"}]))
        assert total == 1 and rows[0].model_year == 2022

    async def test_unknown_filter_column_is_ignored(self, db, people):
        total, _ = await c.users.basic_search(db, s.UserSearchOptions(filters=[{"id": "nope", "value": "x"}]))
        assert total == 4

    async def test_limit_by_enabled(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(limit_by_enabled=True))
        assert total == 3
        assert all(u.enabled for u in rows)

    async def test_filters_combine_with_and(self, db, people):
        total, rows = await c.users.basic_search(
            db,
            s.UserSearchOptions(filters=[{"id": "role", "value": "DRIVER"}, {"id": "enabled", "value": True}]),
        )
        assert total == 1 and rows[0].first_name == "Mike"

    async def test_default_sort_descending_for_orders(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        driver = await build.driver()
        truck = await build.truck()
        early = await build.order(customer, tank)
        later = await build.order(customer, tank, scheduled_on=date.today() + timedelta(days=3), driver=driver, truck=truck)
        _, rows = await c.delivery_orders.basic_search(db, s.DeliveryOrderSearchOptions())
        assert [o.pid for o in rows] == [later.pid, early.pid]

    async def test_raw_return_gives_rows(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(size=2), raw_return=True)
        assert total == 4 and len(rows) == 2


class TestGlobalFilter:
    @pytest.fixture
    async def people(self, build):
        admin = await build.user(s.UserRoles.ADMIN, first_name="Alice", last_name="Anders", email="alice@x.com")
        dispatcher = await build.user(s.UserRoles.DISPATCHER, first_name="Dana", last_name="Dixon", email="dana@x.com")
        driver = await build.driver(first_name="Mike", last_name="Morgan", email="mike@x.com", hire_date=date(2019, 3, 11))
        retired = await build.driver(first_name="Zed", last_name="Zimmer", email="zed@x.com", enabled=False,
                                     hire_date=date(2010, 1, 1))
        return admin, dispatcher, driver, retired

    async def test_match_on_any_searchable_column(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="mor"))
        assert total == 1 and rows[0].last_name == "Morgan"
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="zed@x"))
        assert total == 1 and rows[0].first_name == "Zed"
        total, _ = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="x.com"))
        assert total == 4

    async def test_no_match_returns_empty(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="nobody-here"))
        assert total == 0 and rows == []

    async def test_case_insensitive(self, db, people):
        total_upper, rows_upper = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="MORGAN"))
        total_lower, rows_lower = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="morgan"))
        assert total_upper == 1 and total_lower == 1
        assert rows_upper[0].pid == rows_lower[0].pid

    async def test_blank_global_filter_is_ignored(self, db, people):
        for term in ("", "   ", None):
            total, _ = await c.users.basic_search(db, s.UserSearchOptions(globalFilter=term))
            assert total == 4

    async def test_combines_with_column_filters_using_and(self, db, people):
        total, rows = await c.users.basic_search(
            db,
            s.UserSearchOptions(globalFilter="x.com", filters=[{"id": "role", "value": "DRIVER"}]),
        )
        assert total == 2 and {u.role for u in rows} == {s.UserRoles.DRIVER}
        total, _ = await c.users.basic_search(
            db,
            s.UserSearchOptions(globalFilter="mor", filters=[{"id": "enabled", "value": False}]),
        )
        assert total == 0

    async def test_total_reflects_filtered_count_with_pagination(self, db, people):
        total, rows = await c.users.basic_search(db, s.UserSearchOptions(globalFilter="x.com", start=0, size=1))
        assert total == 4 and len(rows) == 1

    async def test_other_models_use_their_own_columns(self, db, build):
        await build.customer(last_name="Hartwell", town="Millbrook")
        await build.customer(customer_type=s.CustomerTypes.COMMERCIAL, business_name="Acme Fuel",
                             last_name="Smith", town="Dover")
        total, rows = await c.customers.basic_search(db, s.CustomerSearchOptions(globalFilter="acme"))
        assert total == 1 and rows[0].business_name == "Acme Fuel"
        total, _ = await c.customers.basic_search(db, s.CustomerSearchOptions(globalFilter="dover"))
        assert total == 1
        total, _ = await c.customers.basic_search(db, s.CustomerSearchOptions(globalFilter="hart"))
        assert total == 1

        await build.truck(make="International")
        await build.truck(make="Kenworth")
        total, _ = await c.trucks.basic_search(db, s.TruckSearchOptions(globalFilter="kenw"))
        assert total == 1

    async def test_model_without_search_columns_ignores_global_filter(self, db, people):
        class Plain(c.CRUDBase):
            """CRUD with no searchable columns declared."""

        total, _ = await Plain(c.users.model, s.User).basic_search(db, s.UserSearchOptions(globalFilter="mor"))
        assert total == 4
