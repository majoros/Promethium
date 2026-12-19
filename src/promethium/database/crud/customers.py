from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDCustomers(
    CRUDBase[s.Customer, s.CustomerCreate, s.CustomerUpdate, s.CustomerSearchOptions]
):
    global_search_columns = (
        "first_name", "last_name", "business_name", "email", "phone", "town", "street_address",
    )

    async def get_by_email(self, db: AsyncSession, email: str) -> Optional[s.Customer]:
        """Get a customer by contact email."""
        stmt = select(self.model).where(self.model.email == email)
        result = await db.execute(stmt)
        obj = result.scalars().first()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_type(
        self, db: AsyncSession, customer_type: s.CustomerTypes, enabled_only: bool = True
    ) -> List[s.Customer]:
        """Get all customers of one type, ordered by last name."""
        stmt = select(self.model).where(self.model.customer_type == customer_type)
        if enabled_only:
            stmt = stmt.where(self.model.enabled.is_(True))
        stmt = stmt.order_by(self.model.last_name, self.model.first_name)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_by_town(self, db: AsyncSession, town: str, enabled_only: bool = True) -> List[s.Customer]:
        """Get customers whose billing town matches (case-insensitive)."""
        stmt = select(self.model).where(self.model.town.ilike(town))
        if enabled_only:
            stmt = stmt.where(self.model.enabled.is_(True))
        stmt = stmt.order_by(self.model.last_name, self.model.first_name)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


customers = CRUDCustomers(m.Customers, s.Customer)
