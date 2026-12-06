import hashlib
import hmac
import secrets
from datetime import UTC, datetime
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c

DRIVER_ONLY_FIELDS = ("license_number", "license_expires_on", "hire_date")

PBKDF2_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 600_000


# -----------------------------
# Password hashing
# -----------------------------
def hash_password(password: str) -> str:
    """Salted PBKDF2-HMAC-SHA256. Stored as algorithm$iterations$salt$hash."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"{PBKDF2_ALGORITHM}${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    try:
        algorithm, iterations, salt, expected = hashed.split("$", 3)
        if algorithm != PBKDF2_ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(digest.hex(), expected)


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
            **data.model_dump(exclude={"password", "email"}),
            email=email,
            hashed_password=hash_password(data.password),
        )
        return await super().create(db_data)

    @err
    async def update(self, pid: UUID, data: s.UserUpdate) -> s.User:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)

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
        return await super().update(pid, s.UserUpdate(**changes))

    @err
    async def change_password(self, pid: UUID, new_password: str) -> s.User:
        await self.get_by_pid(pid)
        if len(new_password) < 8:
            raise exp.PromethiumInvalidError("Password must be at least 8 characters.", self.object_name)
        return await c.users.update(self.db, pid=pid, obj_in={"hashed_password": hash_password(new_password)})

    @err
    async def authenticate(self, email: str, password: str) -> s.User:
        """Verify credentials and stamp last_login_at. Raises PromethiumAuthError on failure."""
        stmt_user = await c.users.get_by_email(db=self.db, email=email.lower())
        hashed = await self._hashed_password(email.lower())
        if stmt_user is None or hashed is None or not verify_password(password, hashed):
            raise exp.PromethiumAuthError("Invalid email or password.", self.object_name)
        if not stmt_user.enabled:
            raise exp.PromethiumAuthError("This account is disabled.", self.object_name)
        return await c.users.update(self.db, pid=stmt_user.pid, obj_in={"last_login_at": datetime.now(UTC)})

    async def _hashed_password(self, email: str) -> Optional[str]:
        from sqlalchemy import select
        from ..database import models as m

        result = await self.db.execute(select(m.Users.hashed_password).where(m.Users.email == email))
        return result.scalar_one_or_none()

    @err
    async def delete(self, pid: UUID) -> bool:
        await self.get_by_pid(pid)
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.UserSearchOptions) -> tuple[int, List[s.User]]:
        return await super().search(search_options)


# Factory function is capital to mimic a class
def UserManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return UserFactory(c.users, db)
