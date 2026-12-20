"""
Seed the development database from local_dev_data through the managers, so every
row passes the same validation and business rules as the API.
"""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from . import local_dev_data as ldd
from ... import schemas as s
from ...database import crud as c
from ...managers.delivery_orders import DeliveryOrderFactory
from ...managers.invoices import InvoiceFactory
from ...managers.payments import PaymentFactory
from ...managers import (
    CustomerManager,
    DeliveryOrderManager,
    InvoiceManager,
    PaymentManager,
    TankManager,
    TruckManager,
    UserManager,
)

# Hours (UTC) at which backdated deliveries are stamped, cycled by seed position.
DELIVERY_HOURS = (8, 9, 10, 11, 13, 14, 15)
# Days between an invoice and each successive payment on it.
PAYMENT_LAG_DAYS = 3


async def seed_users(db: AsyncSession) -> dict[str, s.User]:
    um = UserManager(db)
    users: dict[str, s.User] = {}
    for row in ldd.users:
        user = await um.create(s.UserCreate(**row, password=ldd.DEV_PASSWORD))
        users[user.email] = user
    logger.info(f"Seeded {len(users)} users")
    return users


async def seed_trucks(db: AsyncSession) -> dict[str, s.Truck]:
    tm = TruckManager(db)
    trucks: dict[str, s.Truck] = {}
    for row in ldd.trucks:
        truck = await tm.create(s.TruckCreate(**row))
        trucks[truck.truck_number] = truck
    logger.info(f"Seeded {len(trucks)} trucks")
    return trucks


async def seed_customers(db: AsyncSession) -> tuple[dict[str, s.Customer], dict[tuple[str, str], s.Tank]]:
    cm = CustomerManager(db)
    tkm = TankManager(db)
    customers: dict[str, s.Customer] = {}
    tanks: dict[tuple[str, str], s.Tank] = {}
    for row in ldd.customers:
        row = dict(row)
        tank_rows = row.pop("tanks", [])
        customer = await cm.create(s.CustomerCreate(**row))
        customers[customer.email] = customer
        for tank_row in tank_rows:
            tank_row = {
                "street_address": customer.street_address,
                "town": customer.town,
                "state": customer.state,
                "postal_code": customer.postal_code,
                **tank_row,
            }
            days_since_delivery = tank_row.pop("days_since_delivery", None)
            if days_since_delivery is not None:
                tank_row["last_delivery_on"] = date.today() - timedelta(days=days_since_delivery)
            tank = await tkm.create(s.TankCreate(customer_pid=customer.pid, **tank_row))
            tanks[(customer.email, tank.label)] = tank
    logger.info(f"Seeded {len(customers)} customers with {len(tanks)} tanks")
    return customers, tanks


def _at(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=UTC)


async def _backdate_invoice(
    db: AsyncSession, day: date, finished_at: datetime, invoice: s.Invoice, payments: list[s.Payment]
) -> None:
    """Issue the invoice on the delivery day and spread its payments over the days after it."""
    terms = invoice.due_on - invoice.issued_on  # the customer's payment terms, as the manager applied them
    last_touched = finished_at
    now = datetime.now(UTC)
    for index, payment in enumerate(payments, start=1):
        paid_on = min(day + timedelta(days=PAYMENT_LAG_DAYS * index), date.today())
        last_touched = min(_at(paid_on, 10), now)
        await c.payments.update(
            db,
            pid=payment.pid,
            obj_in={"paid_on": paid_on, "created_at": last_touched, "updated_at": last_touched},
        )
    await c.invoices.update(
        db,
        pid=invoice.pid,
        obj_in={"issued_on": day, "due_on": day + terms, "created_at": finished_at, "updated_at": last_touched},
    )


async def backdate_order(
    db: AsyncSession,
    row: dict,
    hour: int,
    order: s.DeliveryOrder,
    invoice: s.Invoice | None,
    payments: list[s.Payment],
) -> None:
    """
    Move a finished order, its invoice, payments and tank into the past.

    This writes through the CRUD layer and skips the managers on purpose: the managers
    rightly refuse past dates from the API, but the seed is manufacturing history so the
    boards and reports have data on any day. The order is already in its final state, and the
    invoice status already follows its payments; only dates change here.
    """
    day = date.today() + timedelta(days=row["days_from_today"])
    finished_at = _at(day, hour)
    changes = {"scheduled_on": day, "created_at": _at(day, 6), "updated_at": finished_at}
    delivered = order.status == s.OrderStatuses.DELIVERED
    if delivered:
        changes["delivered_at"] = finished_at
    await c.delivery_orders.update(db, pid=order.pid, obj_in=changes)
    if delivered:
        await c.tanks.update(db, pid=order.tank_pid, obj_in={"last_delivery_on": day})
        await _backdate_invoice(db, day, finished_at, invoice, payments)


async def _drive_order(
    om: DeliveryOrderFactory,
    row: dict,
    order: s.DeliveryOrder,
    users: dict[str, s.User],
    trucks: dict[str, s.Truck],
) -> s.DeliveryOrder:
    """Walk a new order through the manager transitions to the state the row asks for."""
    state = s.OrderStatuses(row["state"])
    if state == s.OrderStatuses.CANCELLED:
        return await om.cancel(order.pid, reason=row.get("cancel_reason"))
    if state == s.OrderStatuses.PENDING:
        return order

    # Past rows are planned for today because the manager rejects past dates; backdate_order fixes them.
    scheduled_on = max(date.today() + timedelta(days=row["days_from_today"]), date.today())
    order = await om.schedule(order.pid, scheduled_on, users[row["driver"]].pid, trucks[row["truck"]].pid)
    if state == s.OrderStatuses.SCHEDULED:
        return order

    order = await om.dispatch(order.pid)
    if state == s.OrderStatuses.DISPATCHED:
        return order

    return await om.complete(order.pid, delivered_gallons=Decimal(row["delivered_gallons"]))


async def _record_payments(
    im: InvoiceFactory, pm: PaymentFactory, order: s.DeliveryOrder, rows: list[dict], recorded_by_pid
) -> list[s.Payment]:
    payments: list[s.Payment] = []
    for payment_row in rows:
        invoice = await im.get_by_order(order.pid)
        amount = Decimal(payment_row["amount"]) if "amount" in payment_row else InvoiceFactory.balance_due(invoice)
        payments.append(
            await pm.create(
                s.PaymentCreate(
                    invoice_pid=invoice.pid,
                    amount=amount,
                    method=s.PaymentMethods(payment_row["method"]),
                    reference=payment_row.get("reference"),
                ),
                recorded_by_pid=recorded_by_pid,
            )
        )
    return payments


async def seed_delivery_orders(
    db: AsyncSession,
    users: dict[str, s.User],
    trucks: dict[str, s.Truck],
    customers: dict[str, s.Customer],
    tanks: dict[tuple[str, str], s.Tank],
) -> None:
    admin = next(u for u in users.values() if u.role == s.UserRoles.ADMIN)
    im = InvoiceManager(db)
    om = DeliveryOrderManager(db, im)
    pm = PaymentManager(db, im)

    counts = {"orders": 0, "invoices": 0, "payments": 0}
    # Oldest first, so a tank's last delivery date ends up as its most recent delivery.
    rows = sorted(ldd.delivery_orders, key=lambda r: r.get("days_from_today", 0))
    for position, row in enumerate(rows):
        order = await om.create(
            s.DeliveryOrderCreate(
                order_type=s.OrderTypes(row["order_type"]),
                customer_pid=customers[row["customer"]].pid,
                tank_pid=tanks[(row["customer"], row["tank"])].pid,
                requested_gallons=Decimal(row["requested_gallons"]),
                price_per_gallon=Decimal(ldd.POSTED_PRICE_PER_GALLON),
                delivery_notes=row.get("delivery_notes"),
            ),
            created_by_pid=admin.pid,
        )
        counts["orders"] += 1
        order = await _drive_order(om, row, order, users, trucks)

        invoice, payments = None, []
        if order.status == s.OrderStatuses.DELIVERED:
            payments = await _record_payments(im, pm, order, row.get("payments", []), admin.pid)
            invoice = await im.get_by_order(order.pid)
            counts["invoices"] += 1
            counts["payments"] += len(payments)

        if row.get("days_from_today", 0) < 0:
            await backdate_order(db, row, DELIVERY_HOURS[position % len(DELIVERY_HOURS)], order, invoice, payments)

    logger.info(
        f"Seeded {counts['orders']} delivery orders, {counts['invoices']} invoices, {counts['payments']} payments"
    )


async def seed_it(db: AsyncSession) -> None:
    users = await seed_users(db)
    trucks = await seed_trucks(db)
    customers, tanks = await seed_customers(db)
    await seed_delivery_orders(db, users, trucks, customers, tanks)
