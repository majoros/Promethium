from __future__ import annotations

from datetime import date, datetime as dt

from sqlalchemy import Date, DateTime, Index, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasEnabled, HasPid, HasTimestamps
from ... import schemas as s


class Users(HasPid, HasEnabled, HasTimestamps, PromethiumBase):
    """Application users: admins, dispatchers and drivers."""

    email: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    first_name: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    last_name: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    phone: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})

    role: Mapped[s.UserRoles] = mapped_column(
        SAEnum(s.UserRoles),
        nullable=False,
        default=s.UserRoles.DISPATCHER,
        info={"searchable": True},
    )

    last_login_at: Mapped[dt | None] = mapped_column(DateTime(timezone=True), nullable=True, info={"searchable": True})

    # Credentials. Never searchable: these must not be filterable through the search API.
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    # Reserved for a future Google/Apple sign-in: provider name and the provider's user id.
    auth_provider: Mapped[str | None] = mapped_column(String, nullable=True)
    provider_subject: Mapped[str | None] = mapped_column(String, nullable=True)

    # Driver-only fields. Null for admins and dispatchers.
    license_number: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    license_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True, info={"searchable": True})
    hire_date: Mapped[date | None] = mapped_column(Date, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    assigned_orders: Mapped[list["DeliveryOrders"]] = relationship(
        "DeliveryOrders",
        back_populates="driver",
        foreign_keys="DeliveryOrders.driver_pid",
        lazy="raise",
    )

    __table_args__ = (
        Index("ix_users__email", "email", unique=True),
        Index("ix_users__role", "role"),
        Index("ix_users__last_name", "last_name"),
        {
            "info": {
                "searchable": True,
                "default_search": ["first_name", "last_name", "email", "phone"],
                "default_sort": "last_name",
            }
        },
    )
