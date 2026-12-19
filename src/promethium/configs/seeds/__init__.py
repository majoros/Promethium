"""
Seed the development database from local_dev_data through the managers, so every
row passes the same validation and business rules as the API.
"""

from datetime import date, timedelta
from decimal import Decimal

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from . import local_dev_data as ldd
from ... import schemas as s
from ...managers.invoices import InvoiceFactory
from ...managers import (
    CustomerManager,
    DeliveryOrderManager,
    InvoiceManager,
    PaymentManager,
    TankManager,
    TruckManager,
    UserManager,
)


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
            tank = await tkm.create(s.TankCreate(customer_pid=customer.pid, **tank_row))
            tanks[(customer.email, tank.label)] = tank
    logger.info(f"Seeded {len(customers)} customers with {len(tanks)} tanks")
    return customers, tanks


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
    for row in ldd.delivery_orders:
        customer = customers[row["customer"]]
        tank = tanks[(row["customer"], row["tank"])]
        driver = users[row["driver"]] if row.get("driver") else None
        truck = trucks[row["truck"]] if row.get("truck") else None
        scheduled_on = (
            date.today() + timedelta(days=row["days_from_today"]) if "days_from_today" in row else None
        )
        state = s.OrderStatuses(row["state"])

        order = await om.create(
            s.DeliveryOrderCreate(
                order_type=s.OrderTypes(row["order_type"]),
                customer_pid=customer.pid,
                tank_pid=tank.pid,
                requested_gallons=Decimal(row["requested_gallons"]),
                price_per_gallon=Decimal(ldd.POSTED_PRICE_PER_GALLON),
                delivery_notes=row.get("delivery_notes"),
            ),
            created_by_pid=admin.pid,
        )
        counts["orders"] += 1

        if state == s.OrderStatuses.CANCELLED:
            await om.cancel(order.pid, reason=row.get("cancel_reason"))
            continue
        if state == s.OrderStatuses.PENDING:
            continue

        order = await om.schedule(order.pid, scheduled_on, driver.pid, truck.pid)
        if state == s.OrderStatuses.SCHEDULED:
            continue

        order = await om.dispatch(order.pid)
        if state == s.OrderStatuses.DISPATCHED:
            continue

        order = await om.complete(order.pid, delivered_gallons=Decimal(row["delivered_gallons"]))
        counts["invoices"] += 1

        for payment_row in row.get("payments", []):
            invoice = await im.get_by_order(order.pid)
            amount = (
                Decimal(payment_row["amount"]) if "amount" in payment_row else InvoiceFactory.balance_due(invoice)
            )
            await pm.create(
                s.PaymentCreate(
                    invoice_pid=invoice.pid,
                    amount=amount,
                    method=s.PaymentMethods(payment_row["method"]),
                    reference=payment_row.get("reference"),
                ),
                recorded_by_pid=admin.pid,
            )
            counts["payments"] += 1

    logger.info(
        f"Seeded {counts['orders']} delivery orders, {counts['invoices']} invoices, {counts['payments']} payments"
    )


async def seed_it(db: AsyncSession) -> None:
    users = await seed_users(db)
    trucks = await seed_trucks(db)
    customers, tanks = await seed_customers(db)
    await seed_delivery_orders(db, users, trucks, customers, tanks)
