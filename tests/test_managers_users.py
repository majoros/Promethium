"""User manager: role-specific fields, uniqueness, and the role policy hierarchy."""

from datetime import date
from uuid import uuid4

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import UserManager, policy_for
from promethium.managers.users import AdminPolicy, DispatcherPolicy, DriverPolicy, RolePolicy


def user_of(role: s.UserRoles, pid=None) -> s.User:
    return s.User(pid=pid or uuid4(), email="x@y", first_name="A", last_name="B", role=role)


def order_for(driver_pid) -> s.DeliveryOrder:
    return s.DeliveryOrder(
        pid=uuid4(), order_number="ORD-1", status=s.OrderStatuses.DISPATCHED, customer_pid=uuid4(),
        tank_pid=uuid4(), driver_pid=driver_pid, requested_gallons=100, price_per_gallon=4,
    )


class TestRolePolicies:
    def test_policy_for_each_role(self):
        assert isinstance(policy_for(user_of(s.UserRoles.ADMIN)), AdminPolicy)
        assert isinstance(policy_for(user_of(s.UserRoles.DISPATCHER)), DispatcherPolicy)
        assert isinstance(policy_for(user_of(s.UserRoles.DRIVER)), DriverPolicy)
        for cls in (AdminPolicy, DispatcherPolicy, DriverPolicy):
            assert issubclass(cls, RolePolicy)

    def test_base_policy_denies_everything(self):
        policy = RolePolicy()
        user = user_of(s.UserRoles.DRIVER)
        assert not policy.can_manage_users()
        assert not policy.can_manage_customers()
        assert not policy.can_manage_trucks()
        assert not policy.can_dispatch_orders()
        assert not policy.can_record_delivery(user, order_for(user.pid))
        assert not policy.can_manage_invoices()
        assert not policy.can_view_reports()

    def test_admin_can_do_everything(self):
        policy = AdminPolicy()
        assert policy.can_manage_users()
        assert policy.can_manage_customers()
        assert policy.can_manage_trucks()
        assert policy.can_dispatch_orders()
        assert policy.can_record_delivery(user_of(s.UserRoles.ADMIN), order_for(uuid4()))
        assert policy.can_manage_invoices()
        assert policy.can_view_reports()

    def test_dispatcher_cannot_manage_users(self):
        policy = DispatcherPolicy()
        assert not policy.can_manage_users()
        assert policy.can_manage_customers()
        assert policy.can_dispatch_orders()
        assert policy.can_manage_invoices()
        assert policy.can_view_reports()

    def test_driver_can_only_record_own_deliveries(self):
        policy = DriverPolicy()
        driver = user_of(s.UserRoles.DRIVER)
        assert policy.can_record_delivery(driver, order_for(driver.pid))
        assert not policy.can_record_delivery(driver, order_for(uuid4()))
        assert not policy.can_dispatch_orders()
        assert not policy.can_manage_customers()
        assert not policy.can_view_reports()


class TestCreate:
    async def test_email_is_lowercased(self, db):
        user = await UserManager(db).create(
            s.UserCreate(email="Alice@Promethium.LOCAL", first_name="Alice", last_name="Anders", role=s.UserRoles.ADMIN)
        )
        assert user.email == "alice@promethium.local"
        assert await UserManager(db).get_by_email("ALICE@promethium.local") is not None

    async def test_duplicate_email_rejected(self, db, build):
        await build.user(email="dup@x.com")
        with pytest.raises(exp.PromethiumDuplicateError):
            await build.user(email="DUP@x.com")

    async def test_driver_requires_license(self, db):
        with pytest.raises(exp.PromethiumInvalidError, match="license_number"):
            await UserManager(db).create(
                s.UserCreate(email="d@x.com", first_name="D", last_name="R", role=s.UserRoles.DRIVER)
            )

    async def test_non_driver_cannot_have_driver_fields(self, db):
        with pytest.raises(exp.PromethiumInvalidError, match="Only drivers"):
            await UserManager(db).create(
                s.UserCreate(email="d@x.com", first_name="D", last_name="R", hire_date=date(2020, 1, 1))
            )

    async def test_driver_fields_are_stored(self, build):
        driver = await build.driver(license_number="CDL-9", license_expires_on=date(2030, 1, 1))
        assert driver.license_number == "CDL-9"
        assert driver.license_expires_on == date(2030, 1, 1)
        assert driver.role == s.UserRoles.DRIVER


class TestUpdate:
    async def test_update_basic_fields(self, db, build):
        user = await build.user()
        updated = await UserManager(db).update(user.pid, s.UserUpdate(phone="555-0100", first_name="New"))
        assert updated.phone == "555-0100" and updated.first_name == "New"
        assert updated.last_name == user.last_name

    async def test_update_email_lowercases_and_checks_collisions(self, db, build):
        a = await build.user(email="a@x.com")
        b = await build.user(email="b@x.com")
        um = UserManager(db)
        assert (await um.update(a.pid, s.UserUpdate(email="A2@X.com"))).email == "a2@x.com"
        with pytest.raises(exp.PromethiumDuplicateError):
            await um.update(a.pid, s.UserUpdate(email="B@x.com"))
        # Re-saving your own email is fine.
        assert (await um.update(b.pid, s.UserUpdate(email="b@x.com"))).email == "b@x.com"

    async def test_role_change_revalidates_driver_fields(self, db, build):
        driver = await build.driver()
        um = UserManager(db)
        with pytest.raises(exp.PromethiumInvalidError, match="Only drivers"):
            await um.update(driver.pid, s.UserUpdate(role=s.UserRoles.DISPATCHER))
        dispatcher = await build.user()
        with pytest.raises(exp.PromethiumInvalidError, match="license_number"):
            await um.update(dispatcher.pid, s.UserUpdate(role=s.UserRoles.DRIVER))
        promoted = await um.update(dispatcher.pid, s.UserUpdate(role=s.UserRoles.DRIVER, license_number="CDL-1"))
        assert promoted.role == s.UserRoles.DRIVER

    async def test_update_missing_user(self, db):
        with pytest.raises(exp.PromethiumNotFoundError):
            await UserManager(db).update(uuid4(), s.UserUpdate(phone="1"))


class TestReadsAndDelete:
    async def test_get_drivers_and_by_role(self, db, build):
        await build.user(s.UserRoles.ADMIN)
        active = await build.driver()
        await build.driver(enabled=False)
        um = UserManager(db)
        assert [d.pid for d in await um.get_drivers()] == [active.pid]
        assert len(await um.get_drivers(enabled_only=False)) == 2
        assert len(await um.get_by_role(s.UserRoles.ADMIN)) == 1

    async def test_get_by_pid_missing(self, db):
        with pytest.raises(exp.PromethiumNotFoundError):
            await UserManager(db).get_by_pid(uuid4())

    async def test_get_by_email_missing_returns_none(self, db):
        assert await UserManager(db).get_by_email("nobody@x.com") is None

    async def test_delete(self, db, build):
        user = await build.user()
        um = UserManager(db)
        assert await um.delete(user.pid) is True
        with pytest.raises(exp.PromethiumNotFoundError):
            await um.delete(user.pid)

    async def test_deleting_a_driver_clears_orders_but_keeps_them(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        driver = await build.driver()
        truck = await build.truck()
        order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=date.today())
        assert order.status == s.OrderStatuses.SCHEDULED
        await UserManager(db).delete(driver.pid)
        from promethium.managers import DeliveryOrderManager

        after = await DeliveryOrderManager(db).get_by_pid(order.pid)
        assert after.driver_pid is None and after.driver is None

    async def test_search(self, db, build):
        await build.user(first_name="Alice", last_name="Anders")
        await build.driver(first_name="Mike", last_name="Morgan")
        total, rows = await UserManager(db).search(s.UserSearchOptions(filters=[{"id": "role", "value": "DRIVER"}]))
        assert total == 1 and rows[0].first_name == "Mike"


class TestLastAdminGuard:
    async def test_disabling_the_only_admin_is_refused(self, db, build):
        admin = await build.user(s.UserRoles.ADMIN)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await UserManager(db).update(admin.pid, s.UserUpdate(enabled=False))
        assert (await UserManager(db).get_by_pid(admin.pid)).enabled is True

    async def test_demoting_the_only_admin_is_refused(self, db, build):
        admin = await build.user(s.UserRoles.ADMIN)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await UserManager(db).update(admin.pid, s.UserUpdate(role=s.UserRoles.DISPATCHER))
        assert (await UserManager(db).get_by_pid(admin.pid)).role == s.UserRoles.ADMIN

    async def test_deleting_the_only_admin_is_refused(self, db, build):
        admin = await build.user(s.UserRoles.ADMIN)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await UserManager(db).delete(admin.pid)
        assert (await UserManager(db).get_by_pid(admin.pid)).pid == admin.pid

    async def test_second_admin_can_be_disabled_only_while_another_remains(self, db, build):
        first = await build.user(s.UserRoles.ADMIN)
        second = await build.user(s.UserRoles.ADMIN)
        um = UserManager(db)
        assert (await um.update(first.pid, s.UserUpdate(enabled=False))).enabled is False
        remaining = await um.get_by_role(s.UserRoles.ADMIN)
        assert [a.pid for a in remaining] == [second.pid]
        with pytest.raises(exp.PromethiumInvalidStateError):
            await um.update(second.pid, s.UserUpdate(enabled=False))
        assert (await um.get_by_pid(second.pid)).enabled is True

    async def test_disabling_a_dispatcher_is_allowed(self, db, build):
        await build.user(s.UserRoles.ADMIN)
        dispatcher = await build.user(s.UserRoles.DISPATCHER)
        updated = await UserManager(db).update(dispatcher.pid, s.UserUpdate(enabled=False))
        assert updated.enabled is False

    async def test_deleting_a_disabled_admin_and_a_dispatcher_is_allowed(self, db, build):
        first = await build.user(s.UserRoles.ADMIN)
        await build.user(s.UserRoles.ADMIN)
        dispatcher = await build.user(s.UserRoles.DISPATCHER)
        um = UserManager(db)
        await um.update(first.pid, s.UserUpdate(enabled=False))
        assert await um.delete(first.pid) is True
        assert await um.delete(dispatcher.pid) is True
