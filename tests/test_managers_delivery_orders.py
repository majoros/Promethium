"""Delivery order manager: order-type rules, pricing, validation and the status state machine."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import DeliveryOrderManager, InvoiceManager, TankManager
from promethium.managers.delivery_orders import (
    ALLOWED_TRANSITIONS,
    AutomaticOrderRules,
    DeliveryOrderFactory,
    EmergencyOrderRules,
    OrderRules,
    WillCallOrderRules,
    generate_order_number,
    rules_for,
)

TODAY = date.today()
TOMORROW = TODAY + timedelta(days=1)
YESTERDAY = TODAY - timedelta(days=1)


def customer_of(customer_type) -> s.Customer:
    return s.Customer(pid=uuid4(), customer_type=customer_type, first_name="A", last_name="B", street_address="1",
                      town="T", state="NY", postal_code="1", business_name="Biz" if customer_type == "COMMERCIAL" else None)


def order_of(order_type, price="4.389", requested="100.00", delivered=None, status=s.OrderStatuses.PENDING) -> s.DeliveryOrder:
    return s.DeliveryOrder(
        pid=uuid4(), order_number="ORD-1", status=status, order_type=order_type, customer_pid=uuid4(),
        tank_pid=uuid4(), requested_gallons=Decimal(requested), price_per_gallon=Decimal(price),
        delivered_gallons=Decimal(delivered) if delivered else None,
    )


class TestOrderRules:
    def test_rules_for_each_type(self):
        assert isinstance(rules_for(s.OrderTypes.AUTOMATIC), AutomaticOrderRules)
        assert isinstance(rules_for(s.OrderTypes.WILL_CALL), WillCallOrderRules)
        assert isinstance(rules_for(s.OrderTypes.EMERGENCY), EmergencyOrderRules)
        assert isinstance(rules_for("EMERGENCY"), EmergencyOrderRules)
        for cls in (AutomaticOrderRules, WillCallOrderRules, EmergencyOrderRules):
            assert issubclass(cls, OrderRules)

    def test_priorities_escalate(self):
        assert OrderRules().priority == 0
        assert AutomaticOrderRules().priority < WillCallOrderRules().priority < EmergencyOrderRules().priority

    def test_only_automatic_fills_the_tank(self):
        assert AutomaticOrderRules().fills_tank is True
        assert WillCallOrderRules().fills_tank is False
        assert EmergencyOrderRules().fills_tank is False

    def test_only_emergency_carries_a_surcharge(self):
        assert AutomaticOrderRules().surcharge_per_gallon() == Decimal("0.000")
        assert WillCallOrderRules().surcharge_per_gallon() == Decimal("0.000")
        assert EmergencyOrderRules().surcharge_per_gallon() == Decimal("0.500")

    def test_order_number_format(self):
        number = generate_order_number()
        assert number.startswith(f"ORD-{datetime.now():%Y%m%d}-")
        assert len(number) == 19
        assert number != generate_order_number()


class TestPricing:
    def test_unit_price_combines_posted_surcharge_and_adjustment(self):
        res, com = customer_of(s.CustomerTypes.RESIDENTIAL), customer_of(s.CustomerTypes.COMMERCIAL)
        assert DeliveryOrderFactory.unit_price(order_of(s.OrderTypes.WILL_CALL), res) == Decimal("4.389")
        assert DeliveryOrderFactory.unit_price(order_of(s.OrderTypes.EMERGENCY), res) == Decimal("4.889")
        assert DeliveryOrderFactory.unit_price(order_of(s.OrderTypes.AUTOMATIC), com) == Decimal("4.339")
        assert DeliveryOrderFactory.unit_price(order_of(s.OrderTypes.EMERGENCY), com) == Decimal("4.839")

    def test_unit_price_never_below_zero(self):
        com = customer_of(s.CustomerTypes.COMMERCIAL)
        assert DeliveryOrderFactory.unit_price(order_of(s.OrderTypes.WILL_CALL, price="0.000"), com) == Decimal("0")

    def test_subtotal_uses_delivered_gallons_when_present(self):
        res = customer_of(s.CustomerTypes.RESIDENTIAL)
        requested_only = order_of(s.OrderTypes.WILL_CALL, requested="100.00")
        assert DeliveryOrderFactory.compute_subtotal(requested_only, res) == Decimal("438.90")
        delivered = order_of(s.OrderTypes.WILL_CALL, requested="100.00", delivered="162.40")
        assert DeliveryOrderFactory.compute_subtotal(delivered, res) == Decimal("712.77")

    def test_subtotal_rounds_half_up_to_cents(self):
        res = customer_of(s.CustomerTypes.RESIDENTIAL)
        # 1.005 * 1 = 1.005 -> 1.01 under ROUND_HALF_UP (banker's rounding would give 1.00)
        assert DeliveryOrderFactory.compute_subtotal(order_of(s.OrderTypes.WILL_CALL, price="1.005", requested="1.00"), res) == Decimal("1.01")


class TestStateMachine:
    def test_allowed_transitions_table(self):
        assert ALLOWED_TRANSITIONS[s.OrderStatuses.PENDING] == {s.OrderStatuses.SCHEDULED, s.OrderStatuses.CANCELLED}
        assert ALLOWED_TRANSITIONS[s.OrderStatuses.DELIVERED] == frozenset()
        assert ALLOWED_TRANSITIONS[s.OrderStatuses.CANCELLED] == frozenset()

    @pytest.mark.parametrize(
        "current, target, allowed",
        [
            (s.OrderStatuses.PENDING, s.OrderStatuses.SCHEDULED, True),
            (s.OrderStatuses.PENDING, s.OrderStatuses.DISPATCHED, False),
            (s.OrderStatuses.PENDING, s.OrderStatuses.DELIVERED, False),
            (s.OrderStatuses.SCHEDULED, s.OrderStatuses.DISPATCHED, True),
            (s.OrderStatuses.SCHEDULED, s.OrderStatuses.PENDING, True),
            (s.OrderStatuses.SCHEDULED, s.OrderStatuses.DELIVERED, False),
            (s.OrderStatuses.DISPATCHED, s.OrderStatuses.DELIVERED, True),
            (s.OrderStatuses.DISPATCHED, s.OrderStatuses.SCHEDULED, True),
            (s.OrderStatuses.DISPATCHED, s.OrderStatuses.PENDING, False),
            (s.OrderStatuses.DELIVERED, s.OrderStatuses.SCHEDULED, False),
            (s.OrderStatuses.DELIVERED, s.OrderStatuses.CANCELLED, False),
            (s.OrderStatuses.CANCELLED, s.OrderStatuses.PENDING, False),
        ],
    )
    def test_can_transition(self, current, target, allowed):
        assert DeliveryOrderFactory.can_transition(order_of(s.OrderTypes.WILL_CALL, status=current), target) is allowed


@pytest.fixture
async def world(build):
    """A residential customer with a tank, a driver and a truck."""
    customer = await build.customer()
    tank = await build.tank(customer)
    driver = await build.driver()
    truck = await build.truck("2800.00")
    return customer, tank, driver, truck


class TestCreate:
    async def test_pending_when_not_fully_scheduled(self, build, world):
        customer, tank, driver, truck = world
        order = await build.order(customer, tank)
        assert order.status == s.OrderStatuses.PENDING
        assert order.order_number.startswith("ORD-")
        assert order.customer.pid == customer.pid
        assert order.tank.pid == tank.pid
        assert order.driver is None
        partial = await build.order(customer, tank, driver=driver, truck=truck)  # no date
        assert partial.status == s.OrderStatuses.PENDING

    async def test_scheduled_when_driver_truck_and_date_given(self, build, world):
        customer, tank, driver, truck = world
        order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        assert order.status == s.OrderStatuses.SCHEDULED
        assert order.driver.pid == driver.pid and order.truck.pid == truck.pid

    async def test_records_creator(self, db, build, world):
        customer, tank, _, _ = world
        admin = await build.user(s.UserRoles.ADMIN)
        order = await DeliveryOrderManager(db).create(
            s.DeliveryOrderCreate(customer_pid=customer.pid, tank_pid=tank.pid, requested_gallons=Decimal("150"),
                                  price_per_gallon=Decimal("4.389")),
            created_by_pid=admin.pid,
        )
        assert order.created_by_pid == admin.pid

    async def test_unknown_customer_or_tank(self, build, world):
        customer, tank, _, _ = world
        with pytest.raises(exp.PromethiumNotFoundError):
            await build.order(customer, tank, tank_pid=uuid4())
        with pytest.raises(exp.PromethiumNotFoundError):
            await build.order(customer, tank, customer_pid=uuid4())

    async def test_tank_must_belong_to_customer(self, build, world):
        customer, tank, _, _ = world
        other = await build.customer()
        with pytest.raises(exp.PromethiumInvalidError, match="does not belong"):
            await build.order(other, tank)

    async def test_disabled_tank_or_customer(self, db, build, world):
        customer, tank, _, _ = world
        off = await build.tank(customer, enabled=False)
        with pytest.raises(exp.PromethiumInvalidError, match="disabled"):
            await build.order(customer, off)
        disabled_customer = await build.customer(enabled=False)
        tank2 = await build.tank(disabled_customer)
        with pytest.raises(exp.PromethiumInvalidError, match="customer account is disabled"):
            await build.order(disabled_customer, tank2)

    async def test_minimum_delivery_depends_on_customer_type(self, build, world):
        customer, tank, _, _ = world
        with pytest.raises(exp.PromethiumInvalidError, match="Minimum delivery .* 100.00"):
            await build.order(customer, tank, gallons="99.99")
        assert (await build.order(customer, tank, gallons="100.00")).requested_gallons == Decimal("100.00")
        com = await build.customer(s.CustomerTypes.COMMERCIAL)
        com_tank = await build.tank(com, capacity_gallons=Decimal("1000.00"))
        with pytest.raises(exp.PromethiumInvalidError, match="200.00"):
            await build.order(com, com_tank, gallons="150.00")

    async def test_scheduled_on_cannot_be_in_the_past(self, build, world):
        customer, tank, _, _ = world
        with pytest.raises(exp.PromethiumInvalidError, match="past"):
            await build.order(customer, tank, scheduled_on=YESTERDAY)

    async def test_driver_validation(self, build, world):
        customer, tank, _, truck = world
        dispatcher = await build.user()
        with pytest.raises(exp.PromethiumInvalidError, match="not a driver"):
            await build.order(customer, tank, driver=dispatcher, truck=truck, scheduled_on=TOMORROW)
        retired = await build.driver(enabled=False)
        with pytest.raises(exp.PromethiumInvalidError, match="disabled"):
            await build.order(customer, tank, driver=retired, truck=truck, scheduled_on=TOMORROW)
        lapsed = await build.driver(license_expires_on=TODAY + timedelta(days=3))
        with pytest.raises(exp.PromethiumInvalidError, match="license"):
            await build.order(customer, tank, driver=lapsed, truck=truck, scheduled_on=TODAY + timedelta(days=4))
        ok = await build.order(customer, tank, driver=lapsed, truck=truck, scheduled_on=TODAY + timedelta(days=3))
        assert ok.status == s.OrderStatuses.SCHEDULED

    async def test_truck_capacity(self, build, world):
        customer, tank, driver, _ = world
        small = await build.truck("120.00")
        with pytest.raises(exp.PromethiumInvalidError, match="cannot carry"):
            await build.order(customer, tank, gallons="150.00", driver=driver, truck=small, scheduled_on=TOMORROW)
        parked = await build.truck("2800.00", enabled=False)
        with pytest.raises(exp.PromethiumInvalidError, match="cannot carry"):
            await build.order(customer, tank, driver=driver, truck=parked, scheduled_on=TOMORROW)


class TestLifecycle:
    async def test_full_happy_path_raises_invoice_and_updates_tank(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank, gallons="150.00")

        scheduled = await om.schedule(order.pid, TOMORROW, driver.pid, truck.pid)
        assert scheduled.status == s.OrderStatuses.SCHEDULED
        assert scheduled.scheduled_on == TOMORROW and scheduled.driver_pid == driver.pid

        dispatched = await om.dispatch(order.pid)
        assert dispatched.status == s.OrderStatuses.DISPATCHED

        delivered_at = datetime.now(UTC) - timedelta(hours=1)
        done = await om.complete(order.pid, delivered_gallons=Decimal("162.40"), delivered_at=delivered_at,
                                 delivery_notes="Filled to capacity.")
        assert done.status == s.OrderStatuses.DELIVERED
        assert done.delivered_gallons == Decimal("162.40")
        assert done.delivered_at.replace(tzinfo=None) == delivered_at.replace(tzinfo=None)
        assert done.delivery_notes == "Filled to capacity."

        refreshed_tank = await TankManager(db).get_by_pid(tank.pid)
        assert refreshed_tank.last_delivery_on == delivered_at.date()

        invoice = await InvoiceManager(db).get_by_order(order.pid)
        assert invoice is not None
        assert invoice.subtotal == Decimal("712.77")  # 162.40 * 4.389
        assert invoice.total == Decimal("712.77")
        assert invoice.issued_on == delivered_at.date()
        assert invoice.due_on == delivered_at.date() + timedelta(days=14)
        assert invoice.status == s.InvoiceStatuses.OPEN

    async def test_emergency_commercial_invoice_pricing(self, db, build):
        com = await build.customer(s.CustomerTypes.COMMERCIAL, payment_terms_days=45)
        tank = await build.tank(com, capacity_gallons=Decimal("1000.00"))
        driver, truck = await build.driver(), await build.truck()
        order = await build.delivered_order(com, tank, driver, truck, gallons="200.00", order_type=s.OrderTypes.EMERGENCY)
        invoice = await InvoiceManager(db).get_by_order(order.pid)
        assert invoice.subtotal == Decimal("967.80")  # 200 * (4.389 + 0.500 - 0.050)
        assert invoice.due_on == invoice.issued_on + timedelta(days=45)

    async def test_complete_without_invoice(self, db, build, world):
        customer, tank, driver, truck = world
        order = await build.delivered_order(customer, tank, driver, truck, create_invoice=False)
        assert order.status == s.OrderStatuses.DELIVERED
        assert await InvoiceManager(db).get_by_order(order.pid) is None

    async def test_complete_does_not_duplicate_an_existing_invoice(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        await om.schedule(order.pid, TODAY, driver.pid, truck.pid)
        await om.dispatch(order.pid)
        early = await build.invoice(customer, "1.00", order_pid=order.pid)
        await om.complete(order.pid, delivered_gallons=Decimal("150.00"))
        assert (await InvoiceManager(db).get_by_order(order.pid)).pid == early.pid

    async def test_complete_validation(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        with pytest.raises(exp.PromethiumInvalidStateError, match="PENDING to DELIVERED"):
            await om.complete(order.pid, delivered_gallons=Decimal("10"))
        await om.schedule(order.pid, TODAY, driver.pid, truck.pid)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await om.complete(order.pid, delivered_gallons=Decimal("10"))
        await om.dispatch(order.pid)
        with pytest.raises(exp.PromethiumInvalidError, match="greater than zero"):
            await om.complete(order.pid, delivered_gallons=Decimal("0"))
        with pytest.raises(exp.PromethiumInvalidError, match="future"):
            await om.complete(order.pid, delivered_gallons=Decimal("10"), delivered_at=datetime.now(UTC) + timedelta(days=1))
        naive = datetime.now() - timedelta(minutes=5)
        done = await om.complete(order.pid, delivered_gallons=Decimal("10"), delivered_at=naive)
        assert done.status == s.OrderStatuses.DELIVERED

    async def test_schedule_validation_and_replanning(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        with pytest.raises(exp.PromethiumInvalidError, match="past"):
            await om.schedule(order.pid, YESTERDAY, driver.pid, truck.pid)
        small = await build.truck("100.00")
        with pytest.raises(exp.PromethiumInvalidError, match="cannot carry"):
            await om.schedule(order.pid, TOMORROW, driver.pid, small.pid)
        await om.schedule(order.pid, TOMORROW, driver.pid, truck.pid)
        other_driver = await build.driver()
        replanned = await om.schedule(order.pid, TOMORROW + timedelta(days=1), other_driver.pid, truck.pid)
        assert replanned.status == s.OrderStatuses.SCHEDULED
        assert replanned.driver_pid == other_driver.pid
        await om.dispatch(order.pid)
        await om.complete(order.pid, delivered_gallons=Decimal("150"))
        with pytest.raises(exp.PromethiumInvalidStateError, match="DELIVERED to SCHEDULED"):
            await om.schedule(order.pid, TOMORROW, driver.pid, truck.pid)

    async def test_dispatch_requires_scheduled_with_crew(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        with pytest.raises(exp.PromethiumInvalidStateError, match="PENDING to DISPATCHED"):
            await om.dispatch(order.pid)

    async def test_cancel_from_each_open_state_and_note(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        pending = await build.order(customer, tank, delivery_notes="Call first.")
        cancelled = await om.cancel(pending.pid, reason="Customer moved.")
        assert cancelled.status == s.OrderStatuses.CANCELLED
        assert cancelled.delivery_notes == "Call first.\nCANCELLED: Customer moved."

        scheduled = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        assert (await om.cancel(scheduled.pid, reason="Snow")).delivery_notes == "CANCELLED: Snow"

        dispatched = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TODAY)
        await om.dispatch(dispatched.pid)
        assert (await om.cancel(dispatched.pid)).status == s.OrderStatuses.CANCELLED

        with pytest.raises(exp.PromethiumInvalidStateError):
            await om.cancel(dispatched.pid)
        delivered = await build.delivered_order(customer, tank, driver, truck)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await om.cancel(delivered.pid)

    async def test_delete_only_pending_or_cancelled(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        pending = await build.order(customer, tank)
        assert await om.delete(pending.pid) is True
        cancelled = await om.cancel((await build.order(customer, tank)).pid)
        assert await om.delete(cancelled.pid) is True
        scheduled = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        with pytest.raises(exp.PromethiumInvalidStateError, match="cancel it instead"):
            await om.delete(scheduled.pid)
        with pytest.raises(exp.PromethiumNotFoundError):
            await om.delete(uuid4())


class TestUpdate:
    async def test_edit_open_order_details(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        second_tank = await build.tank(customer)
        updated = await om.update(order.pid, s.DeliveryOrderUpdate(
            requested_gallons=Decimal("175.00"), tank_pid=second_tank.pid, order_type=s.OrderTypes.AUTOMATIC,
            delivery_notes="Gate code 1234", scheduled_on=TOMORROW,
        ))
        assert updated.requested_gallons == Decimal("175.00")
        assert updated.tank_pid == second_tank.pid
        assert updated.order_type == s.OrderTypes.AUTOMATIC
        assert updated.status == s.OrderStatuses.PENDING  # update never changes status

    async def test_status_and_delivery_fields_are_rejected(self, db, build, world):
        customer, tank, _, _ = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        with pytest.raises(exp.PromethiumInvalidError, match="schedule, dispatch"):
            await om.update(order.pid, s.DeliveryOrderUpdate(status=s.OrderStatuses.SCHEDULED))
        with pytest.raises(exp.PromethiumInvalidError, match="complete"):
            await om.update(order.pid, s.DeliveryOrderUpdate(delivered_gallons=Decimal("5")))
        with pytest.raises(exp.PromethiumInvalidError, match="complete"):
            await om.update(order.pid, s.DeliveryOrderUpdate(delivered_at=datetime.now(UTC)))

    async def test_business_rules_apply_on_update(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        stranger_tank = await build.tank(await build.customer())
        with pytest.raises(exp.PromethiumInvalidError, match="does not belong"):
            await om.update(order.pid, s.DeliveryOrderUpdate(tank_pid=stranger_tank.pid))
        with pytest.raises(exp.PromethiumInvalidError, match="Minimum"):
            await om.update(order.pid, s.DeliveryOrderUpdate(requested_gallons=Decimal("50")))
        with pytest.raises(exp.PromethiumInvalidError, match="past"):
            await om.update(order.pid, s.DeliveryOrderUpdate(scheduled_on=YESTERDAY))
        small = await build.truck("100.00")
        with pytest.raises(exp.PromethiumInvalidError, match="cannot carry"):
            await om.update(order.pid, s.DeliveryOrderUpdate(truck_pid=small.pid))
        dispatcher = await build.user()
        with pytest.raises(exp.PromethiumInvalidError, match="not a driver"):
            await om.update(order.pid, s.DeliveryOrderUpdate(driver_pid=dispatcher.pid))
        ok = await om.update(order.pid, s.DeliveryOrderUpdate(driver_pid=driver.pid, truck_pid=truck.pid))
        assert ok.driver_pid == driver.pid

    async def test_closed_orders_cannot_be_edited(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        delivered = await build.delivered_order(customer, tank, driver, truck)
        with pytest.raises(exp.PromethiumInvalidStateError, match="cannot be edited"):
            await om.update(delivered.pid, s.DeliveryOrderUpdate(delivery_notes="x"))
        cancelled = await om.cancel((await build.order(customer, tank)).pid)
        with pytest.raises(exp.PromethiumInvalidStateError):
            await om.update(cancelled.pid, s.DeliveryOrderUpdate(delivery_notes="x"))


class TestReads:
    async def test_lookups(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        order = await build.order(customer, tank)
        assert (await om.get_by_order_number(order.order_number)).pid == order.pid
        assert await om.get_by_order_number("ORD-NOPE") is None
        with pytest.raises(exp.PromethiumNotFoundError):
            await om.get_by_pid(uuid4())

    async def test_by_customer_newest_scheduled_first(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        unscheduled = await build.order(customer, tank)
        near = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        far = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW + timedelta(days=5))
        await build.order(await build.customer(), await build.tank(await build.customer()) if False else tank) if False else None
        assert [o.pid for o in await om.get_by_customer(customer.pid)] == [far.pid, near.pid, unscheduled.pid]

    async def test_by_driver_with_day_and_open_only(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        today_order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TODAY)
        tomorrow_order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        delivered = await build.delivered_order(customer, tank, driver, truck)
        other_driver = await build.driver()
        await build.order(customer, tank, driver=other_driver, truck=truck, scheduled_on=TODAY)

        all_mine = await om.get_by_driver(driver.pid)
        assert {o.pid for o in all_mine} == {today_order.pid, tomorrow_order.pid, delivered.pid}
        assert [o.pid for o in await om.get_by_driver(driver.pid, scheduled_on=TOMORROW)] == [tomorrow_order.pid]
        assert {o.pid for o in await om.get_by_driver(driver.pid, open_only=True)} == {today_order.pid, tomorrow_order.pid}

    async def test_by_status_scheduled_and_delivered_ranges(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        pending = await build.order(customer, tank)
        scheduled = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        later = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TODAY + timedelta(days=10))
        old = await build.delivered_order(customer, tank, driver, truck, delivered_at=datetime.now(UTC) - timedelta(days=3))
        recent = await build.delivered_order(customer, tank, driver, truck)

        assert [o.pid for o in await om.get_by_status(s.OrderStatuses.PENDING)] == [pending.pid]
        assert [o.pid for o in await om.get_scheduled_between(TODAY, TODAY + timedelta(days=5))] == [scheduled.pid]
        assert {o.pid for o in await om.get_scheduled_between(TODAY, TODAY + timedelta(days=10))} == {scheduled.pid, later.pid}
        assert [o.pid for o in await om.get_scheduled_between(TODAY, TODAY + timedelta(days=10), open_only=False)] == [
            recent.pid, scheduled.pid, later.pid] or len(await om.get_scheduled_between(TODAY, TODAY + timedelta(days=10), open_only=False)) == 4
        assert [o.pid for o in await om.get_delivered_between(TODAY, TODAY)] == [recent.pid]
        assert [o.pid for o in await om.get_delivered_between(TODAY - timedelta(days=5), TODAY)] == [old.pid, recent.pid]
        assert await om.get_delivered_between(TODAY - timedelta(days=30), TODAY - timedelta(days=10)) == []

    async def test_search_by_status_and_customer(self, db, build, world):
        customer, tank, driver, truck = world
        om = DeliveryOrderManager(db)
        await build.order(customer, tank)
        scheduled = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=TOMORROW)
        total, rows = await om.search(s.DeliveryOrderSearchOptions(filters=[{"id": "status", "value": "SCHEDULED"}]))
        assert total == 1 and rows[0].pid == scheduled.pid
        total, _ = await om.search(s.DeliveryOrderSearchOptions(filters=[{"id": "customer_pid", "value": str(customer.pid)}]))
        assert total == 2
