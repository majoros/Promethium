from decimal import Decimal
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c


class TruckFactory(
    BaseManager[c.CRUDTrucks, s.TruckCreate, s.TruckCreate, s.TruckUpdate, s.Truck]
):
    object_name = "Truck"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @err
    async def get_by_pid(self, pid: UUID) -> s.Truck:
        return await super().get_by_pid(pid)

    @err
    async def get_by_truck_number(self, truck_number: str) -> Optional[s.Truck]:
        return await c.trucks.get_by_truck_number(db=self.db, truck_number=truck_number)

    @err
    async def get_active(self) -> List[s.Truck]:
        return await c.trucks.get_active(db=self.db)

    @err
    async def create(self, data: s.TruckCreate) -> s.Truck:
        if await c.trucks.get_by_truck_number(db=self.db, truck_number=data.truck_number) is not None:
            raise exp.PromethiumDuplicateError(
                f"A truck numbered '{data.truck_number}' already exists.", self.object_name
            )
        return await super().create(data)

    @err
    async def update(self, pid: UUID, data: s.TruckUpdate) -> s.Truck:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("truck_number") and changes["truck_number"] != existing.truck_number:
            other = await c.trucks.get_by_truck_number(db=self.db, truck_number=changes["truck_number"])
            if other is not None:
                raise exp.PromethiumDuplicateError(
                    f"A truck numbered '{changes['truck_number']}' already exists.", self.object_name
                )
        return await super().update(pid, s.TruckUpdate(**changes))

    @err
    async def delete(self, pid: UUID) -> bool:
        """Delete a truck. Orders that referenced it keep their history with truck_pid cleared."""
        await self.get_by_pid(pid)
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.TruckSearchOptions) -> tuple[int, List[s.Truck]]:
        return await super().search(search_options)

    @staticmethod
    def can_carry(truck: s.Truck, gallons: Decimal) -> bool:
        return truck.enabled and gallons <= truck.capacity_gallons


# Factory function is capital to mimic a class
def TruckManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return TruckFactory(c.trucks, db)
