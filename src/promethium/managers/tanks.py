from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c

# Schedule a refill once this fraction of the tank is estimated to be consumed.
REFILL_AT_CONSUMED_FRACTION = Decimal("0.75")


class TankFactory(
    BaseManager[c.CRUDTanks, s.TankCreate, s.TankCreate, s.TankUpdate, s.Tank]
):
    object_name = "Tank"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @err
    async def get_by_pid(self, pid: UUID) -> s.Tank:
        return await super().get_by_pid(pid)

    @err
    async def get_by_customer(self, customer_pid: UUID, enabled_only: bool = True) -> List[s.Tank]:
        return await c.tanks.get_by_customer(db=self.db, customer_pid=customer_pid, enabled_only=enabled_only)

    @err
    async def get_by_town(self, town: str, enabled_only: bool = True) -> List[s.Tank]:
        return await c.tanks.get_by_town(db=self.db, town=town, enabled_only=enabled_only)

    @err
    async def create(self, data: s.TankCreate) -> s.Tank:
        # Customer must exist; get_by_pid raises NoResultFound -> PromethiumNotFoundError
        await c.customers.get_by_pid(db=self.db, pid=data.customer_pid)
        existing = await c.tanks.get_by_customer_and_label(db=self.db, customer_pid=data.customer_pid, label=data.label)
        if existing is not None:
            raise exp.PromethiumDuplicateError(
                f"This customer already has a tank labelled '{data.label}'.", self.object_name
            )
        return await super().create(data)

    @err
    async def update(self, pid: UUID, data: s.TankUpdate) -> s.Tank:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("label") and changes["label"] != existing.label:
            other = await c.tanks.get_by_customer_and_label(
                db=self.db, customer_pid=existing.customer_pid, label=changes["label"]
            )
            if other is not None:
                raise exp.PromethiumDuplicateError(
                    f"This customer already has a tank labelled '{changes['label']}'.", self.object_name
                )
        return await super().update(pid, s.TankUpdate(**changes))

    @err
    async def delete(self, pid: UUID) -> bool:
        """Delete a tank. Refused while orders reference it."""
        await self.get_by_pid(pid)
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.TankSearchOptions) -> tuple[int, List[s.Tank]]:
        return await super().search(search_options)

    # -----------------------------
    # Refill projection
    # -----------------------------
    @staticmethod
    def estimated_days_between_fills(tank: s.Tank) -> Optional[int]:
        usage = tank.estimated_daily_usage_gallons
        if not usage or usage <= 0:
            return None
        return int(tank.capacity_gallons * REFILL_AT_CONSUMED_FRACTION / usage)

    @classmethod
    def refill_due_on(cls, tank: s.Tank) -> Optional[date]:
        """Projected date the tank needs oil, or None if it cannot be estimated."""
        days = cls.estimated_days_between_fills(tank)
        if days is None or tank.last_delivery_on is None:
            return None
        return tank.last_delivery_on + timedelta(days=days)

    @classmethod
    def is_due_for_refill(cls, tank: s.Tank, as_of: Optional[date] = None) -> bool:
        due = cls.refill_due_on(tank)
        return due is not None and due <= (as_of or date.today())

    @err
    async def get_due_for_refill(self, as_of: Optional[date] = None, within_days: int = 0) -> List[s.Tank]:
        """Enabled tanks whose projected refill date is on or before ``as_of`` plus ``within_days``."""
        horizon = (as_of or date.today()) + timedelta(days=within_days)
        tanks = await c.tanks.get_all(db=self.db)
        due = [t for t in tanks if t.enabled and self.is_due_for_refill(t, horizon)]
        due.sort(key=lambda t: self.refill_due_on(t))
        return due


# Factory function is capital to mimic a class
def TankManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return TankFactory(c.tanks, db)
