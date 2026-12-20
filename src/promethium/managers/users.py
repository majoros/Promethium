from datetime import UTC, datetime
from typing import List, Optional, Type
from uuid import UUID

from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c
from ..security import INVALID_LOGIN, hash_password_async, verify_password_async

DRIVER_ONLY_FIELDS = ("license_number", "license_expires_on", "hire_date")
LAST_ADMIN_MESSAGE = "At least one enabled admin is required."

# -----------------------------
# Role policies (what each role may do)
# -----------------------------
class RolePolicy:
    """Base policy: no access. Each role overrides what it is allowed to do."""

    role: s.UserRoles

    def can_manage_users(self) -> bool:
        return False

    def can_manage_customers(self) -> bool:
        return False

    def can_manage_trucks(self) -> bool:
        return False

    def can_dispatch_orders(self) -> bool:
        return False

    def can_record_delivery(self, user: s.User, order: s.DeliveryOrder) -> bool:
        return False

    def can_manage_invoices(self) -> bool:
        return False

    def can_view_reports(self) -> bool:
        return False


class AdminPolicy(RolePolicy):
    role = s.UserRoles.ADMIN

    def can_manage_users(self) -> bool:
        return True

    def can_manage_customers(self) -> bool:
        return True

    def can_manage_trucks(self) -> bool:
        return True

    def can_dispatch_orders(self) -> bool:
        return True

    def can_record_delivery(self, user: s.User, order: s.DeliveryOrder) -> bool:
        return True

    def can_manage_invoices(self) -> bool:
        return True

    def can_view_reports(self) -> bool:
        return True


class DispatcherPolicy(RolePolicy):
    role = s.UserRoles.DISPATCHER

    def can_manage_customers(self) -> bool:
        return True

    def can_manage_trucks(self) -> bool:
        return True

    def can_dispatch_orders(self) -> bool:
        return True

    def can_record_delivery(self, user: s.User, order: s.DeliveryOrder) -> bool:
        return True

    def can_manage_invoices(self) -> bool:
        return True

    def can_view_reports(self) -> bool:
        return True


class DriverPolicy(RolePolicy):
    role = s.UserRoles.DRIVER

    def can_record_delivery(self, user: s.User, order: s.DeliveryOrder) -> bool:
        return order.driver_pid == user.pid


ROLE_POLICIES: dict[s.UserRoles, RolePolicy] = {
    s.UserRoles.ADMIN: AdminPolicy(),
    s.UserRoles.DISPATCHER: DispatcherPolicy(),
    s.UserRoles.DRIVER: DriverPolicy(),
}


def policy_for(user: s.User) -> RolePolicy:
    return ROLE_POLICIES[s.UserRoles(user.role)]


# -----------------------------
# Manager
# -----------------------------
class UserFactory(
    BaseManager[c.CRUDUsers, s.UserCreate, s.UserDBCreate, s.UserUpdate, s.User]
):
    object_name = "User"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @staticmethod
    def _check_role_fields(role: s.UserRoles, license_number, license_expires_on, hire_date) -> None:
        if role == s.UserRoles.DRIVER:
            if not license_number:
                raise exp.PromethiumInvalidError("Drivers require a license_number.", "User")
        else:
            extra = [
                name for name, value in zip(
                    DRIVER_ONLY_FIELDS, (license_number, license_expires_on, hire_date)
                ) if value is not None
            ]
            if extra:
                raise exp.PromethiumInvalidError(
                    f"Only drivers may set: {', '.join(extra)}.", "User"
                )

    async def _other_enabled_admins(self, pid: UUID) -> int:
        """Count enabled ADMIN users other than `pid`, in this session."""
        admins = await c.users.get_by_role(db=self.db, role=s.UserRoles.ADMIN, enabled_only=True)
        return sum(1 for a in admins if a.pid != pid)

    async def _guard_last_admin(self, existing: s.User, changes: dict) -> None:
        """Refuse a change that would leave no enabled admin."""
        if not (existing.enabled and s.UserRoles(existing.role) == s.UserRoles.ADMIN):
            return
        disabling = changes.get("enabled") is False
        demoting = (
            changes.get("role") is not None and s.UserRoles(changes["role"]) != s.UserRoles.ADMIN
        )
        if (disabling or demoting) and await self._other_enabled_admins(existing.pid) == 0:
            raise exp.PromethiumInvalidStateError(LAST_ADMIN_MESSAGE, self.object_name)

    @err
    async def get_by_pid(self, pid: UUID) -> s.User:
        return await super().get_by_pid(pid)

    @err
    async def get_by_email(self, email: str) -> Optional[s.User]:
        return await c.users.get_by_email(db=self.db, email=email.lower())

    @err
    async def get_drivers(self, enabled_only: bool = True) -> List[s.User]:
        return await c.users.get_drivers(db=self.db, enabled_only=enabled_only)

    @err
    async def get_by_role(self, role: s.UserRoles, enabled_only: bool = True) -> List[s.User]:
        return await c.users.get_by_role(db=self.db, role=role, enabled_only=enabled_only)

    @err
    async def create(self, data: s.UserCreate) -> s.User:
        email = data.email.lower()
        if await c.users.get_by_email(db=self.db, email=email) is not None:
            raise exp.PromethiumDuplicateError(f"A user with email '{email}' already exists.", self.object_name)
        self._check_role_fields(data.role, data.license_number, data.license_expires_on, data.hire_date)

        db_data = s.UserDBCreate(
            **data.model_dump(exclude={"email", "password"}),
            email=email,
            password_hash=await hash_password_async(data.password) if data.password else None,
        )
        return await super().create(db_data)

    @err
    async def update(self, pid: UUID, data: s.UserUpdate) -> s.User:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)
        password = changes.pop("password", None)

        if "email" in changes and changes["email"] is not None:
            changes["email"] = changes["email"].lower()
            other = await c.users.get_by_email(db=self.db, email=changes["email"])
            if other is not None and other.pid != pid:
                raise exp.PromethiumDuplicateError(
                    f"A user with email '{changes['email']}' already exists.", self.object_name
                )

        merged = existing.model_dump() | changes
        self._check_role_fields(
            s.UserRoles(merged["role"]), merged["license_number"], merged["license_expires_on"], merged["hire_date"]
        )
        await self._guard_last_admin(existing, changes)
        if password:
            changes["password_hash"] = await hash_password_async(password)
        # A dict, because UserUpdate has no password_hash field.
        return await super().update(pid, changes)

    @err
    async def authenticate(self, email: str, password: str) -> s.User:
        """
        Verify a login. Unknown email, wrong password and disabled account all
        raise the same error so a caller can not tell which one it was.
        """
        creds = await c.users.get_credentials_by_email(db=self.db, email=email.lower())
        # Always verify, even without a user, so every failure takes the same time.
        ok = await verify_password_async(password, creds.password_hash if creds else None)
        if creds is None or not ok or not creds.enabled:
            logger.debug("Rejected login attempt")
            raise exp.PromethiumAuthError(INVALID_LOGIN, self.object_name)
        return await c.users.update(
            self.db, pid=creds.pid, obj_in={"last_login_at": datetime.now(UTC)}
        )

    @err
    async def change_password(self, pid: UUID, current_password: str, new_password: str) -> bool:
        creds = await c.users.get_credentials_by_pid(db=self.db, pid=pid)
        if creds is None:
            raise exp.PromethiumNotFoundError("The requested User was not found.", self.object_name)
        if not await verify_password_async(current_password, creds.password_hash):
            # 400, not 401: the session is fine, so the frontend must not sign the user out.
            raise exp.PromethiumInvalidError("Current password is incorrect.", self.object_name)
        await c.users.update(self.db, pid=pid, obj_in={"password_hash": await hash_password_async(new_password)})
        return True

    @err
    async def delete(self, pid: UUID) -> bool:
        existing = await self.get_by_pid(pid)
        await self._guard_last_admin(existing, {"enabled": False})
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.UserSearchOptions) -> tuple[int, List[s.User]]:
        return await super().search(search_options)


# Factory function is capital to mimic a class
def UserManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return UserFactory(c.users, db)
