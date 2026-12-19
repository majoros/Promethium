from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDTanks(
    CRUDBase[s.Tank, s.TankCreate, s.TankUpdate, s.TankSearchOptions]
):
    global_search_columns = ("label", "town", "street_address", "postal_code")

    async def get_by_customer(
        self, db: AsyncSession, customer_pid: uuid.UUID, enabled_only: bool = True
    ) -> List[s.Tank]:
        """Get all tanks belonging to a customer, ordered by label."""
        stmt = select(self.model).where(self.model.customer_pid == customer_pid)
        if enabled_only:
            stmt = stmt.where(self.model.enabled.is_(True))
        stmt = stmt.order_by(self.model.label)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_by_customer_and_label(
        self, db: AsyncSession, customer_pid: uuid.UUID, label: str
    ) -> Optional[s.Tank]:
        """Get one tank by its per-customer label."""
        stmt = select(self.model).where(
            self.model.customer_pid == customer_pid,
            self.model.label == label,
        )
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_town(self, db: AsyncSession, town: str, enabled_only: bool = True) -> List[s.Tank]:
        """Get tanks whose delivery town matches (case-insensitive)."""
        stmt = select(self.model).where(self.model.town.ilike(town))
        if enabled_only:
            stmt = stmt.where(self.model.enabled.is_(True))
        stmt = stmt.order_by(self.model.street_address)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


tanks = CRUDTanks(m.Tanks, s.Tank)
