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
from promethium.managers.invoices import InvoiceFactory


@pytest.fixture
async def seeded(db):
    await seed_it(db)
    await db.commit()
    return db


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
        by_state = {}
        for order in orders:
            by_state.setdefault(order.status, []).append(order)
        expected = {}
        for row in ldd.delivery_orders:
            expected[s.OrderStatuses(row["state"])] = expected.get(s.OrderStatuses(row["state"]), 0) + 1
        assert {k: len(v) for k, v in by_state.items()} == expected

        delivered = by_state[s.OrderStatuses.DELIVERED]
        assert all(o.delivered_gallons is not None and o.delivered_at is not None for o in delivered)
        assert all(o.driver_pid and o.truck_pid for o in by_state[s.OrderStatuses.DISPATCHED])
        assert all(o.scheduled_on == date.today() + timedelta(days=1) for o in by_state[s.OrderStatuses.SCHEDULED])
        assert all(o.driver_pid is None for o in by_state[s.OrderStatuses.PENDING])
        assert all("CANCELLED:" in (o.delivery_notes or "") for o in by_state[s.OrderStatuses.CANCELLED])
        assert all(o.price_per_gallon == Decimal(ldd.POSTED_PRICE_PER_GALLON) for o in orders)

    async def test_invoices_and_payments(self, seeded):
        im, pm = InvoiceManager(seeded), PaymentManager(seeded)
        delivered = await DeliveryOrderManager(seeded).get_by_status(s.OrderStatuses.DELIVERED)
        invoices = [await im.get_by_order(o.pid) for o in delivered]
        assert all(inv is not None for inv in invoices)
        expected_payments = sum(len(row.get("payments", [])) for row in ldd.delivery_orders if row["state"] == "DELIVERED")
        payment_count = 0
        for inv in invoices:
            payment_count += len(await pm.get_by_invoice(inv.pid))
        assert payment_count == expected_payments

        # The diner paid in full by ACH; the Baker invoice took a partial check.
        full = next(inv for inv in invoices if inv.status == s.InvoiceStatuses.PAID)
        assert InvoiceFactory.balance_due(full) == Decimal("0.00")
        partial = next(inv for inv in invoices if inv.status == s.InvoiceStatuses.PARTIAL)
        assert InvoiceFactory.amount_paid(partial) == Decimal("300.00")
        assert partial.subtotal == Decimal("712.77")  # 162.40 gal * 4.389

    async def test_tanks_record_their_last_delivery(self, seeded):
        delivered = await DeliveryOrderManager(seeded).get_by_status(s.OrderStatuses.DELIVERED)
        tm = TankManager(seeded)
        for order in delivered:
            assert (await tm.get_by_pid(order.tank_pid)).last_delivery_on == order.delivered_at.date()

    async def test_reports_run_on_seed_data(self, seeded):
        rm = ReportManager(seeded)
        deliveries = await rm.deliveries()
        assert deliveries.deliveries == 2 and deliveries.gallons == Decimal("774.40")
        drivers = await rm.driver_activity()
        assert {row.driver_name for row in drivers.rows} == {"Mike Morgan", "Sara Singh"}
        receivables = await rm.receivables()
        assert receivables.customers == 1 and receivables.balance_due == Decimal("412.77")
        refill = await rm.refill_projection(within_days=30)
        assert refill.tanks >= 1
        assert all(row.last_delivery_on <= date.today() for row in refill.rows)
