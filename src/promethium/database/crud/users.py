from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDUsers(
    CRUDBase[s.User, s.UserDBCreate, s.UserUpdate, s.UserSearchOptions]
):
    global_search_columns = ("first_name", "last_name", "email", "phone", "license_number")

    async def get_by_email(self, db: AsyncSession, email: str) -> Optional[s.User]:
        """Get a user by login email."""
        stmt = select(self.model).where(self.model.email == email)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_role(
        self, db: AsyncSession, role: s.UserRoles, enabled_only: bool = True
    ) -> List[s.User]:
        """Get all users with a given role, ordered by last name."""
        stmt = select(self.model).where(self.model.role == role)
        if enabled_only:
            stmt = stmt.where(self.model.enabled.is_(True))
        stmt = stmt.order_by(self.model.last_name, self.model.first_name)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_drivers(self, db: AsyncSession, enabled_only: bool = True) -> List[s.User]:
        """Get users who can be assigned to deliveries."""
        return await self.get_by_role(db, s.UserRoles.DRIVER, enabled_only=enabled_only)


users = CRUDUsers(m.Users, s.User)
