"""
Shared fixtures. Every test run gets a brand new SQLite database file; every test
starts with empty tables. Nothing in the application is mocked: the managers, CRUD
classes and models run against the real database through SQLAlchemy.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from promethium import schemas as s
from promethium.applications.api import app
from promethium.database import models  # noqa: F401  registers every table on the metadata
from promethium.database.engine import PromethiumBase, get_db
from promethium.managers import (
    CustomerManager,
    DeliveryOrderManager,
    InvoiceManager,
    PaymentManager,
    TankManager,
    TruckManager,
    UserManager,
)

POSTED_PRICE = Decimal("4.389")


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    return tmp_path_factory.mktemp("promethium") / "promethium_test.sqlite"


@pytest_asyncio.fixture(scope="session")
async def engine(db_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")

    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as conn:
        await conn.run_sync(PromethiumBase.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db(engine):
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False)
    async with factory() as session:
        yield session
    async with engine.begin() as conn:
        for table in reversed(PromethiumBase.metadata.sorted_tables):
            await conn.execute(table.delete())


# -----------------------------
# Builders. Each goes through the manager so the rows obey the business rules.
# -----------------------------
class Builders:
    def __init__(self, db: AsyncSession):
        self.db = db
        self._n = 0

    def _next(self) -> int:
        self._n += 1
        return self._n

    async def user(self, role: s.UserRoles = s.UserRoles.DISPATCHER, **overrides) -> s.User:
        n = self._next()
        data = {
            "email": f"user{n}@promethium.local",
            "first_name": "User",
            "last_name": f"Number{n}",
            "role": role,
        }
        if role == s.UserRoles.DRIVER:
            data.update(
                license_number=f"CDL-{n:06d}",
                license_expires_on=date.today() + timedelta(days=365),
                hire_date=date.today() - timedelta(days=365),
            )
        data.update(overrides)
        return await UserManager(self.db).create(s.UserCreate(**data))

    async def driver(self, **overrides) -> s.User:
        return await self.user(role=s.UserRoles.DRIVER, **overrides)

    async def truck(self, capacity: str = "2800.00", **overrides) -> s.Truck:
        n = self._next()
        data = {"truck_number": f"T-{n:02d}", "license_plate": f"OIL {n:04d}", "capacity_gallons": Decimal(capacity)}
        data.update(overrides)
        return await TruckManager(self.db).create(s.TruckCreate(**data))

    async def customer(self, customer_type: s.CustomerTypes = s.CustomerTypes.RESIDENTIAL, **overrides) -> s.Customer:
        n = self._next()
        data = {
            "customer_type": customer_type,
            "first_name": "Jo",
            "last_name": f"Baker{n}",
            "email": f"customer{n}@example.com",
            "street_address": f"{n} Main Street",
            "town": "Millbrook",
            "state": "NY",
            "postal_code": "12545",
        }
        if customer_type == s.CustomerTypes.COMMERCIAL:
            data["business_name"] = f"Business {n}"
        data.update(overrides)
        return await CustomerManager(self.db).create(s.CustomerCreate(**data))

    async def tank(self, customer: s.Customer, **overrides) -> s.Tank:
        n = self._next()
        data = {
            "customer_pid": customer.pid,
            "label": f"Tank {n}",
            "street_address": customer.street_address,
            "town": customer.town,
            "state": customer.state,
            "postal_code": customer.postal_code,
            "capacity_gallons": Decimal("275.00"),
            "estimated_daily_usage_gallons": Decimal("4.50"),
        }
        data.update(overrides)
        return await TankManager(self.db).create(s.TankCreate(**data))

    async def order(
        self,
        customer: s.Customer,
        tank: s.Tank,
        gallons: str = "150.00",
        order_type: s.OrderTypes = s.OrderTypes.WILL_CALL,
        driver: Optional[s.User] = None,
        truck: Optional[s.Truck] = None,
        **overrides,
    ) -> s.DeliveryOrder:
        data = {
            "order_type": order_type,
            "customer_pid": customer.pid,
            "tank_pid": tank.pid,
            "requested_gallons": Decimal(gallons),
            "price_per_gallon": POSTED_PRICE,
            "driver_pid": driver.pid if driver else None,
            "truck_pid": truck.pid if truck else None,
        }
        data.update(overrides)
        return await DeliveryOrderManager(self.db).create(s.DeliveryOrderCreate(**data))

    async def delivered_order(
        self,
        customer: s.Customer,
        tank: s.Tank,
        driver: s.User,
        truck: s.Truck,
        gallons: str = "150.00",
        order_type: s.OrderTypes = s.OrderTypes.WILL_CALL,
        delivered_at=None,
        create_invoice: bool = True,
    ) -> s.DeliveryOrder:
        """Walk an order through PENDING -> SCHEDULED -> DISPATCHED -> DELIVERED."""
        om = DeliveryOrderManager(self.db)
        order = await self.order(customer, tank, gallons=gallons, order_type=order_type)
        await om.schedule(order.pid, date.today(), driver.pid, truck.pid)
        await om.dispatch(order.pid)
        return await om.complete(
            order.pid, delivered_gallons=Decimal(gallons), delivered_at=delivered_at, create_invoice=create_invoice
        )

    async def invoice(self, customer: s.Customer, subtotal: str = "100.00", **overrides) -> s.Invoice:
        data = {"customer_pid": customer.pid, "subtotal": Decimal(subtotal)}
        data.update(overrides)
        return await InvoiceManager(self.db).create(s.InvoiceCreate(**data))

    async def payment(self, invoice: s.Invoice, amount: str, **overrides) -> s.Payment:
        data = {"invoice_pid": invoice.pid, "amount": Decimal(amount), "method": s.PaymentMethods.CHECK}
        data.update(overrides)
        return await PaymentManager(self.db).create(s.PaymentCreate(**data))


@pytest_asyncio.fixture
async def build(db) -> Builders:
    return Builders(db)


@pytest_asyncio.fixture
async def client(db):
    """HTTP client against the real app, with get_db overridden to the test session."""

    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
