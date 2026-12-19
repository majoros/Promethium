import uuid
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .customers import CustomerFactory
from .invoices import InvoiceFactory, InvoiceManager
from .trucks import TruckFactory
from .users import policy_for
from .. import schemas as s, exceptions as exp
from ..database import crud as c


def generate_order_number() -> str:
    return f"ORD-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


# -----------------------------
# Status state machine
# -----------------------------
ALLOWED_TRANSITIONS: dict[s.OrderStatuses, frozenset[s.OrderStatuses]] = {
    s.OrderStatuses.PENDING: frozenset({s.OrderStatuses.SCHEDULED, s.OrderStatuses.CANCELLED}),
    s.OrderStatuses.SCHEDULED: frozenset(
        {s.OrderStatuses.DISPATCHED, s.OrderStatuses.PENDING, s.OrderStatuses.CANCELLED}
    ),
    s.OrderStatuses.DISPATCHED: frozenset(
        {s.OrderStatuses.DELIVERED, s.OrderStatuses.SCHEDULED, s.OrderStatuses.CANCELLED}
    ),
    s.OrderStatuses.DELIVERED: frozenset(),
    s.OrderStatuses.CANCELLED: frozenset(),
}

OPEN_STATUSES = frozenset(
    {s.OrderStatuses.PENDING, s.OrderStatuses.SCHEDULED, s.OrderStatuses.DISPATCHED}
)


# -----------------------------
# Order type rules
# -----------------------------
class OrderRules:
    """Pricing and routing rules shared by all orders. Subclasses override per type."""

    order_type: s.OrderTypes

    @property
    def priority(self) -> int:
        """Higher runs first when building a route."""
        return 0

    @property
    def fills_tank(self) -> bool:
        """True when the driver fills the tank to capacity instead of a set amount."""
        return False

    def surcharge_per_gallon(self) -> Decimal:
        return Decimal("0.000")


class AutomaticOrderRules(OrderRules):
    """Scheduled by the office from usage projections. Driver fills the tank."""

    order_type = s.OrderTypes.AUTOMATIC

    @property
    def priority(self) -> int:
        return 1

    @property
    def fills_tank(self) -> bool:
        return True


class WillCallOrderRules(OrderRules):
    """Customer called in a specific quantity."""

    order_type = s.OrderTypes.WILL_CALL

    @property
    def priority(self) -> int:
        return 2


class EmergencyOrderRules(OrderRules):
    """Customer ran out. Jumps the queue and carries a per-gallon surcharge."""

    order_type = s.OrderTypes.EMERGENCY
    SURCHARGE_PER_GALLON = Decimal("0.500")

    @property
    def priority(self) -> int:
        return 3

    def surcharge_per_gallon(self) -> Decimal:
        return self.SURCHARGE_PER_GALLON


ORDER_RULES: dict[s.OrderTypes, OrderRules] = {
    s.OrderTypes.AUTOMATIC: AutomaticOrderRules(),
    s.OrderTypes.WILL_CALL: WillCallOrderRules(),
    s.OrderTypes.EMERGENCY: EmergencyOrderRules(),
}


def rules_for(order_type: s.OrderTypes) -> OrderRules:
    return ORDER_RULES[s.OrderTypes(order_type)]


# -----------------------------
# Manager
# -----------------------------
class DeliveryOrderFactory(
    BaseManager[
        c.CRUDDeliveryOrders,
        s.DeliveryOrderCreate,
        s.DeliveryOrderDBCreate,
        s.DeliveryOrderUpdate,
        s.DeliveryOrder,
    ]
):
    object_name = "DeliveryOrder"

    def __init__(self, model: Type[ModelManager], db: AsyncSession, im: Optional[InvoiceFactory] = None):
        self.im = im if im else InvoiceManager(db=db)
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    # -----------------------------
    # Pricing helpers
    # -----------------------------
    @staticmethod
    def unit_price(order: s.DeliveryOrder, customer: s.Customer) -> Decimal:
        """Posted price plus order-type surcharge plus customer-type adjustment, never below zero."""
        price = (
            order.price_per_gallon
            + rules_for(order.order_type).surcharge_per_gallon()
            + CustomerFactory.price_adjustment_per_gallon(customer)
        )
        return max(price, Decimal("0"))

    @classmethod
    def compute_subtotal(cls, order: s.DeliveryOrder, customer: s.Customer) -> Decimal:
        gallons = order.delivered_gallons if order.delivered_gallons is not None else order.requested_gallons
        return (gallons * cls.unit_price(order, customer)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def can_transition(order: s.DeliveryOrder, new_status: s.OrderStatuses) -> bool:
        return new_status in ALLOWED_TRANSITIONS[s.OrderStatuses(order.status)]

    def _require_transition(self, order: s.DeliveryOrder, new_status: s.OrderStatuses) -> None:
        if not self.can_transition(order, new_status):
            raise exp.PromethiumInvalidStateError(
                f"Order {order.order_number} cannot move from {order.status.value} to {new_status.value}.",
                self.object_name,
            )

    # -----------------------------
    # Validation helpers
    # -----------------------------
    async def _check_tank(self, customer_pid: UUID, tank_pid: UUID) -> s.Tank:
        tank = await c.tanks.get_by_pid(db=self.db, pid=tank_pid)
        if tank.customer_pid != customer_pid:
            raise exp.PromethiumInvalidError("The tank does not belong to this customer.", self.object_name)
        if not tank.enabled:
            raise exp.PromethiumInvalidError(f"Tank '{tank.label}' is disabled.", self.object_name)
        return tank

    async def _check_driver(self, driver_pid: UUID, on: Optional[date]) -> s.User:
        driver = await c.users.get_by_pid(db=self.db, pid=driver_pid)
        if driver.role != s.UserRoles.DRIVER:
            raise exp.PromethiumInvalidError(f"{driver.first_name} {driver.last_name} is not a driver.", self.object_name)
        if not driver.enabled:
            raise exp.PromethiumInvalidError("The driver's account is disabled.", self.object_name)
        if driver.license_expires_on is not None and driver.license_expires_on < (on or date.today()):
            raise exp.PromethiumInvalidError("The driver's license will be expired on the delivery date.", self.object_name)
        return driver

    async def _check_truck(self, truck_pid: UUID, gallons: Decimal) -> s.Truck:
        truck = await c.trucks.get_by_pid(db=self.db, pid=truck_pid)
        if not TruckFactory.can_carry(truck, gallons):
            raise exp.PromethiumInvalidError(
                f"Truck {truck.truck_number} cannot carry {gallons} gallons.", self.object_name
            )
        return truck

    # -----------------------------
    # Reads
    # -----------------------------
    @err
    async def get_by_pid(self, pid: UUID) -> s.DeliveryOrder:
        return await super().get_by_pid(pid)

    @err
    async def get_by_order_number(self, order_number: str) -> Optional[s.DeliveryOrder]:
        return await c.delivery_orders.get_by_order_number(db=self.db, order_number=order_number)

    @err
    async def get_by_customer(self, customer_pid: UUID) -> List[s.DeliveryOrder]:
        return await c.delivery_orders.get_by_customer(db=self.db, customer_pid=customer_pid)

    @err
    async def get_by_driver(
        self, driver_pid: UUID, scheduled_on: Optional[date] = None, open_only: bool = False
    ) -> List[s.DeliveryOrder]:
        statuses = list(OPEN_STATUSES) if open_only else None
        return await c.delivery_orders.get_by_driver(
            db=self.db, driver_pid=driver_pid, scheduled_on=scheduled_on, statuses=statuses
        )

    @err
    async def get_by_status(self, status: s.OrderStatuses) -> List[s.DeliveryOrder]:
        return await c.delivery_orders.get_by_status(db=self.db, status=status)

    @err
    async def get_scheduled_between(
        self, start_on: date, end_on: date, open_only: bool = True
    ) -> List[s.DeliveryOrder]:
        statuses = list(OPEN_STATUSES) if open_only else None
        return await c.delivery_orders.get_scheduled_between(
            db=self.db, start_on=start_on, end_on=end_on, statuses=statuses
        )

    @err
    async def get_delivered_between(self, start_on: date, end_on: date) -> List[s.DeliveryOrder]:
        return await c.delivery_orders.get_delivered_between(db=self.db, start_on=start_on, end_on=end_on)

    # -----------------------------
    # Writes
    # -----------------------------
    @err
    async def create(self, data: s.DeliveryOrderCreate, created_by_pid: Optional[UUID] = None) -> s.DeliveryOrder:
        """
        Create an order. The tank must belong to the customer and the request must meet
        the customer's minimum. If a driver, truck and date are all given the order is
        created SCHEDULED, otherwise PENDING.
        """
        customer = await c.customers.get_by_pid(db=self.db, pid=data.customer_pid)
        if not customer.enabled:
            raise exp.PromethiumInvalidError("The customer account is disabled.", self.object_name)
        await self._check_tank(data.customer_pid, data.tank_pid)

        minimum = CustomerFactory.minimum_delivery_gallons(customer)
        if data.requested_gallons < minimum:
            raise exp.PromethiumInvalidError(
                f"Minimum delivery for this customer is {minimum} gallons.", self.object_name
            )
        if data.scheduled_on is not None and data.scheduled_on < date.today():
            raise exp.PromethiumInvalidError("scheduled_on cannot be in the past.", self.object_name)
        if data.driver_pid is not None:
            await self._check_driver(data.driver_pid, data.scheduled_on)
        if data.truck_pid is not None:
            await self._check_truck(data.truck_pid, data.requested_gallons)

        fully_scheduled = all(v is not None for v in (data.driver_pid, data.truck_pid, data.scheduled_on))
        db_data = s.DeliveryOrderDBCreate(
            **data.model_dump(),
            order_number=generate_order_number(),
            status=s.OrderStatuses.SCHEDULED if fully_scheduled else s.OrderStatuses.PENDING,
            created_by_pid=created_by_pid,
        )
        return await super().create(db_data)

    @err
    async def update(self, pid: UUID, data: s.DeliveryOrderUpdate) -> s.DeliveryOrder:
        """
        Edit an open order's details. Status changes go through schedule, dispatch,
        complete and cancel so the state machine is enforced.
        """
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)

        if changes.get("status") is not None:
            raise exp.PromethiumInvalidError(
                "Use schedule, dispatch, complete or cancel to change status.", self.object_name
            )
        if existing.status not in OPEN_STATUSES:
            raise exp.PromethiumInvalidStateError(
                f"Order {existing.order_number} is {existing.status.value} and cannot be edited.", self.object_name
            )
        for field in ("delivered_gallons", "delivered_at"):
            if changes.get(field) is not None:
                raise exp.PromethiumInvalidError(f"Use complete() to record {field}.", self.object_name)

        merged = existing.model_dump() | changes
        if changes.get("tank_pid") is not None:
            await self._check_tank(existing.customer_pid, changes["tank_pid"])
        if changes.get("requested_gallons") is not None:
            customer = await c.customers.get_by_pid(db=self.db, pid=existing.customer_pid)
            minimum = CustomerFactory.minimum_delivery_gallons(customer)
            if changes["requested_gallons"] < minimum:
                raise exp.PromethiumInvalidError(
                    f"Minimum delivery for this customer is {minimum} gallons.", self.object_name
                )
        if changes.get("scheduled_on") is not None and changes["scheduled_on"] < date.today():
            raise exp.PromethiumInvalidError("scheduled_on cannot be in the past.", self.object_name)
        if changes.get("driver_pid") is not None:
            await self._check_driver(changes["driver_pid"], merged["scheduled_on"])
        if changes.get("truck_pid") is not None:
            await self._check_truck(changes["truck_pid"], merged["requested_gallons"])

        return await super().update(pid, s.DeliveryOrderUpdate(**changes))

    @err
    async def schedule(
        self, pid: UUID, scheduled_on: date, driver_pid: UUID, truck_pid: UUID
    ) -> s.DeliveryOrder:
        """Assign a day, driver and truck. PENDING -> SCHEDULED (or re-plan a SCHEDULED order)."""
        existing = await self.get_by_pid(pid)
        if existing.status != s.OrderStatuses.SCHEDULED:
            self._require_transition(existing, s.OrderStatuses.SCHEDULED)
        if scheduled_on < date.today():
            raise exp.PromethiumInvalidError("scheduled_on cannot be in the past.", self.object_name)
        await self._check_driver(driver_pid, scheduled_on)
        await self._check_truck(truck_pid, existing.requested_gallons)
        return await c.delivery_orders.update(
            self.db,
            pid=pid,
            obj_in={
                "status": s.OrderStatuses.SCHEDULED,
                "scheduled_on": scheduled_on,
                "driver_pid": driver_pid,
                "truck_pid": truck_pid,
            },
        )

    @err
    async def dispatch(self, pid: UUID) -> s.DeliveryOrder:
        """Driver is on the road. SCHEDULED -> DISPATCHED."""
        existing = await self.get_by_pid(pid)
        self._require_transition(existing, s.OrderStatuses.DISPATCHED)
        if existing.driver_pid is None or existing.truck_pid is None:
            raise exp.PromethiumInvalidStateError(
                "An order needs a driver and truck before it can be dispatched.", self.object_name
            )
        return await c.delivery_orders.update(self.db, pid=pid, obj_in={"status": s.OrderStatuses.DISPATCHED})

    @err
    async def complete(
        self,
        pid: UUID,
        delivered_gallons: Decimal,
        delivered_at: Optional[datetime] = None,
        delivery_notes: Optional[str] = None,
        create_invoice: bool = True,
    ) -> s.DeliveryOrder:
        """
        Record the delivery. DISPATCHED -> DELIVERED. Updates the tank's last delivery
        date and, by default, raises the invoice from the delivered gallons.
        """
        existing = await self.get_by_pid(pid)
        self._require_transition(existing, s.OrderStatuses.DELIVERED)
        if delivered_gallons <= 0:
            raise exp.PromethiumInvalidError("delivered_gallons must be greater than zero.", self.object_name)
        delivered_at = delivered_at or datetime.now(UTC)
        if delivered_at.tzinfo is None:
            delivered_at = delivered_at.replace(tzinfo=UTC)
        if delivered_at > datetime.now(UTC):
            raise exp.PromethiumInvalidError("delivered_at cannot be in the future.", self.object_name)

        changes = {
            "status": s.OrderStatuses.DELIVERED,
            "delivered_gallons": delivered_gallons,
            "delivered_at": delivered_at,
        }
        if delivery_notes is not None:
            changes["delivery_notes"] = delivery_notes
        order = await c.delivery_orders.update(self.db, pid=pid, obj_in=changes)

        await c.tanks.update(self.db, pid=order.tank_pid, obj_in={"last_delivery_on": delivered_at.date()})

        if create_invoice and await c.invoices.get_by_order(db=self.db, order_pid=pid) is None:
            customer = await c.customers.get_by_pid(db=self.db, pid=order.customer_pid)
            await self.im.create(
                s.InvoiceCreate(
                    customer_pid=order.customer_pid,
                    order_pid=order.pid,
                    issued_on=delivered_at.date(),
                    subtotal=self.compute_subtotal(order, customer),
                )
            )
        return await self.get_by_pid(pid)

    @err
    async def cancel(self, pid: UUID, reason: Optional[str] = None) -> s.DeliveryOrder:
        """Cancel an open order. Any open status -> CANCELLED."""
        existing = await self.get_by_pid(pid)
        self._require_transition(existing, s.OrderStatuses.CANCELLED)
        changes = {"status": s.OrderStatuses.CANCELLED}
        if reason:
            changes["delivery_notes"] = (
                f"{existing.delivery_notes}\nCANCELLED: {reason}" if existing.delivery_notes else f"CANCELLED: {reason}"
            )
        return await c.delivery_orders.update(self.db, pid=pid, obj_in=changes)

    @err
    async def delete(self, pid: UUID) -> bool:
        """Only orders that never went out (PENDING or CANCELLED) can be deleted."""
        existing = await self.get_by_pid(pid)
        if existing.status not in (s.OrderStatuses.PENDING, s.OrderStatuses.CANCELLED):
            raise exp.PromethiumInvalidStateError(
                f"Order {existing.order_number} is {existing.status.value}; cancel it instead of deleting.",
                self.object_name,
            )
        return await super().delete(pid)

    @err
    async def search(
        self, search_options: s.DeliveryOrderSearchOptions, user: Optional[s.User] = None
    ) -> tuple[int, List[s.DeliveryOrder]]:
        # Drivers only ever see the orders assigned to them
        if user is not None and not policy_for(user).can_dispatch_orders():
            search_options.limit_by_user = True
        return await super().search(search_options, user_pid=user.pid if user else None)


# Factory function is capital to mimic a class
def DeliveryOrderManager(db: AsyncSession, im: Optional[InvoiceFactory] = None):  # noqa NOSONAR(S1542)
    return DeliveryOrderFactory(c.delivery_orders, db, im)
