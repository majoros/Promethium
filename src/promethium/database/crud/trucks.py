from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDTrucks(
    CRUDBase[s.Truck, s.TruckCreate, s.TruckUpdate, s.TruckSearchOptions]
):
    global_search_columns = ("truck_number", "license_plate", "make", "model")

    async def get_by_truck_number(self, db: AsyncSession, truck_number: str) -> Optional[s.Truck]:
        """Get a truck by its fleet number."""
        stmt = select(self.model).where(self.model.truck_number == truck_number)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_active(self, db: AsyncSession) -> List[s.Truck]:
        """Get trucks that are in service, ordered by fleet number."""
        stmt = (
            select(self.model)
            .where(self.model.enabled.is_(True))
            .order_by(self.model.truck_number)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


trucks = CRUDTrucks(m.Trucks, s.Truck)
