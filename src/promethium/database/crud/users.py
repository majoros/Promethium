from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDUsers(
    CRUDBase[s.User, s.UserDBCreate, s.UserUpdate, s.UserSearchOptions]
):
    global_search_columns = ("first_name", "last_name", "email", "phone", "license_number")
    unsearchable_columns = ("password_hash", "auth_provider", "provider_subject")

    async def get_by_email(self, db: AsyncSession, email: str) -> Optional[s.User]:
        """Get a user by login email."""
        stmt = select(self.model).where(self.model.email == email)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_credentials_by_email(self, db: AsyncSession, email: str) -> Optional[s.UserCredentials]:
        """Get a user with its password hash by login email. Internal use only."""
        return await self._get_credentials(db, self.model.email == email)

    async def get_credentials_by_pid(self, db: AsyncSession, pid: UUID) -> Optional[s.UserCredentials]:
        """Get a user with its password hash by PID. Internal use only."""
        return await self._get_credentials(db, self.model.pid == pid)

    async def _get_credentials(self, db: AsyncSession, condition) -> Optional[s.UserCredentials]:
        result = await db.execute(select(self.model).where(condition))
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return s.UserCredentials.model_validate(obj, from_attributes=True)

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
