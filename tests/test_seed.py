"""The development seed loads cleanly through the managers and lands in the expected states."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from promethium import schemas as s
from promethium.configs.seeds import local_dev_data as ldd, seed_it
from promethium.managers import (
    CustomerManager,
    DeliveryOrderManager,
    InvoiceManager,
    PaymentManager,
    ReportManager,
    TankManager,
    TruckManager,
    UserManager,
)
from promethium.managers.customers import CustomerFactory
from promethium.managers.invoices import InvoiceFactory


@pytest.fixture
async def seeded(db):
    await seed_it(db)
    await db.commit()
    return db


def offset_date(row: dict) -> date:
    return date.today() + timedelta(days=row["days_from_today"])


def delivered_rows(pairs, start_offset=None):
    """Seed rows that end DELIVERED, optionally only those on or after an offset from today."""
    return [
        (row, order)
        for row, order in pairs
        if row["state"] == "DELIVERED" and (start_offset is None or row["days_from_today"] >= start_offset)
    ]


async def row_orders(db) -> list[tuple[dict, s.DeliveryOrder]]:
    """Pair each seed row with the order it created: customer, tank, request and type are unique per row."""
    customers = {c.email: c for c in await CustomerManager(db).get_all()}
    tanks = {(t.customer_pid, t.label): t for t in await TankManager(db).get_all()}
    orders = await DeliveryOrderManager(db).get_all()
    by_key = {(o.customer_pid, o.tank_pid, o.requested_gallons, o.order_type): o for o in orders}
    assert len(by_key) == len(orders)
    pairs = []
    for row in ldd.delivery_orders:
        customer = customers[row["customer"]]
        tank = tanks[(customer.pid, row["tank"])]
        key = (customer.pid, tank.pid, Decimal(row["requested_gallons"]), s.OrderTypes(row["order_type"]))
        pairs.append((row, by_key[key]))
    assert len(pairs) == len(ldd.delivery_orders)
    return pairs


async def expected_invoice(db, row, order) -> tuple[Decimal, Decimal]:
    """Invoice total and amount paid the seed row should produce."""
    customer = await CustomerManager(db).get_by_pid(order.customer_pid)
    total = DeliveryOrderManager(db).compute_subtotal(order, customer)
    payments = row.get("payments", [])
    if any("amount" not in p for p in payments):
        return total, total
    return total, sum((Decimal(p["amount"]) for p in payments), Decimal("0.00"))


class TestSeed:
    async def test_reference_rows(self, seeded):
        users = await UserManager(seeded).get_all()
        assert len(users) == len(ldd.users)
        assert {u.email for u in users} == {row["email"] for row in ldd.users}
        assert len(await UserManager(seeded).get_drivers()) == sum(1 for row in ldd.users if row["role"] == "DRIVER")
        assert len(await TruckManager(seeded).get_all()) == len(ldd.trucks)
        customers = await CustomerManager(seeded).get_all()
        assert len(customers) == len(ldd.customers)
        expected_tanks = sum(len(row["tanks"]) for row in ldd.customers)
        assert len(await TankManager(seeded).get_all()) == expected_tanks

    async def test_orders_reach_their_seeded_state(self, seeded):
        orders = await DeliveryOrderManager(seeded).get_all()
        assert len(orders) == len(ldd.delivery_orders)
        pairs = await row_orders(seeded)
        users = {u.email: u for u in await UserManager(seeded).get_all()}
        trucks = {t.truck_number: t for t in await TruckManager(seeded).get_all()}

        for row, order in pairs:
            assert order.status.value == row["state"]
            assert order.price_per_gallon == Decimal(ldd.POSTED_PRICE_PER_GALLON)
            assert order.scheduled_on == (offset_date(row) if "days_from_today" in row else None)
            if row["state"] in ("SCHEDULED", "DISPATCHED", "DELIVERED"):
                assert order.driver_pid == users[row["driver"]].pid
                assert order.truck_pid == trucks[row["truck"]].pid
            if row["state"] == "DELIVERED":
                assert order.delivered_gallons == Decimal(row["delivered_gallons"])
                assert order.delivered_at is not None
            if row["state"] == "PENDING":
                assert order.driver_pid is None and order.scheduled_on is None
            if row["state"] == "CANCELLED" and "cancel_reason" in row:
                assert "CANCELLED:" in (order.delivery_notes or "")

    async def test_past_orders_are_backdated(self, seeded):
        past = [(row, order) for row, order in await row_orders(seeded) if row.get("days_from_today", 0) < 0]
        assert past
        for row, order in past:
            day = offset_date(row)
            assert order.created_at.date() == day and order.updated_at.date() == day
            if row["state"] == "DELIVERED":
                assert order.delivered_at.date() == day
            else:
                assert order.delivered_at is None

    async def test_board_windows_have_orders_and_every_driver_is_busy(self, seeded):
        rows = [row for row in ldd.delivery_orders if "days_from_today" in row]
        assert sum(1 for row in rows if -7 <= row["days_from_today"] <= -1) >= 7
        assert sum(1 for row in rows if 1 <= row["days_from_today"] <= 7) >= 8
        assert {row["days_from_today"] for row in rows if row["days_from_today"] > 0} == set(range(1, 8))
        assert any(row["order_type"] == "EMERGENCY" and row["days_from_today"] == 1 for row in rows)
        assert sum(1 for row in ldd.delivery_orders if row["state"] == "PENDING") >= 2

        driver_days: dict[str, set[int]] = {}
        for row in rows:
            if row.get("driver"):
                driver_days.setdefault(row["driver"], set()).add(row["days_from_today"])
        drivers = {u["email"] for u in ldd.users if u["role"] == "DRIVER"}
        assert set(driver_days) == drivers
        assert all(len(days) >= 3 for days in driver_days.values())

    async def test_invoices_and_payments(self, seeded):
        im, pm = InvoiceManager(seeded), PaymentManager(seeded)
        pairs = delivered_rows(await row_orders(seeded))
        assert pairs
        statuses = set()
        for row, order in pairs:
            invoice = await im.get_by_order(order.pid)
            customer = await CustomerManager(seeded).get_by_pid(order.customer_pid)
            total, paid = await expected_invoice(seeded, row, order)
            assert invoice.total == total
            assert InvoiceFactory.amount_paid(invoice) == paid
            assert len(await pm.get_by_invoice(invoice.pid)) == len(row.get("payments", []))
            assert invoice.status == (
                s.InvoiceStatuses.PAID if paid >= total else s.InvoiceStatuses.PARTIAL if paid else s.InvoiceStatuses.OPEN
            )
            assert invoice.due_on == invoice.issued_on + timedelta(days=CustomerFactory.payment_terms_days(customer))
            for payment in invoice.payments:
                assert invoice.issued_on <= payment.paid_on <= date.today()
            if row["days_from_today"] < 0:
                assert invoice.issued_on == order.delivered_at.date() == offset_date(row)
                assert invoice.created_at.date() == invoice.issued_on
                for payment in invoice.payments:
                    # created_at is clamped to now, which can sit a UTC day before a local paid_on.
                    assert payment.paid_on - timedelta(days=1) <= payment.created_at.date() <= payment.paid_on
            statuses.add(invoice.status)
        assert statuses == {s.InvoiceStatuses.PAID, s.InvoiceStatuses.PARTIAL, s.InvoiceStatuses.OPEN}

        # The Baker invoice took a partial check; 162.40 gal * 4.389 is the price check on the posted rate.
        baker = next(o for r, o in pairs if r["customer"] == "john.baker@example.com" and r["days_from_today"] == 0)
        partial = await im.get_by_order(baker.pid)
        assert partial.status == s.InvoiceStatuses.PARTIAL
        assert InvoiceFactory.amount_paid(partial) == Decimal("300.00")
        assert partial.subtotal == Decimal("712.77")

    async def test_exactly_one_invoice_is_overdue(self, seeded):
        im = InvoiceManager(seeded)
        overdue = await im.get_overdue()
        assert len(overdue) == 1
        assert overdue[0].due_on < date.today() and overdue[0].status != s.InvoiceStatuses.PAID

        stale_row, stale_order = next(
            (row, order) for row, order in await row_orders(seeded) if row.get("days_from_today") == -40
        )
        assert overdue[0].order_pid == stale_order.pid
        assert "payments" not in stale_row

    async def test_tanks_record_their_last_delivery(self, seeded):
        pairs = delivered_rows(await row_orders(seeded))
        tanks = {(t.customer_pid, t.label): t for t in await TankManager(seeded).get_all()}
        customers = {c.email: c for c in await CustomerManager(seeded).get_all()}
        for customer_row in ldd.customers:
            customer = customers[customer_row["email"]]
            for tank_row in customer_row["tanks"]:
                tank = tanks[(customer.pid, tank_row["label"])]
                dates = [o.delivered_at.date() for _, o in pairs if o.tank_pid == tank.pid]
                expected = max(dates) if dates else date.today() - timedelta(days=tank_row["days_since_delivery"])
                assert tank.last_delivery_on == expected

    async def test_reports_run_on_seed_data(self, seeded):
        rm = ReportManager(seeded)
        pairs = await row_orders(seeded)
        recent = delivered_rows(pairs, start_offset=-29)  # the default report window is 30 days ending today

        deliveries = await rm.deliveries()
        assert deliveries.deliveries == len(recent)
        assert deliveries.gallons == sum((o.delivered_gallons for _, o in recent), Decimal("0"))
        wide = await rm.deliveries(start_on=date.today() - timedelta(days=45))
        assert wide.deliveries == len(delivered_rows(pairs)) == len(recent) + 1

        names = {f"{u['first_name']} {u['last_name']}": u["email"] for u in ldd.users}
        drivers = await rm.driver_activity()
        assert {names[row.driver_name] for row in drivers.rows} == {row["driver"] for row, _ in recent}

        receivables = await rm.receivables()
        balances = {}
        for row, order in delivered_rows(pairs):
            total, paid = await expected_invoice(seeded, row, order)
            if total > paid:
                balances[order.customer_pid] = balances.get(order.customer_pid, Decimal("0")) + total - paid
        assert receivables.customers == len(balances)
        assert receivables.balance_due == sum(balances.values(), Decimal("0"))
        assert receivables.overdue_balance > 0

        refill = await rm.refill_projection(within_days=30)
        assert refill.tanks >= 1
        assert all(row.last_delivery_on <= date.today() for row in refill.rows)
