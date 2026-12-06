from __future__ import annotations

from sqlalchemy import Boolean, Index, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasEnabled, HasPid, HasTimestamps
from ... import schemas as s


class Customers(HasPid, HasEnabled, HasTimestamps, PromethiumBase):
    """Customer accounts. Delivery addresses and tank details live in tanks."""

    customer_type: Mapped[s.CustomerTypes] = mapped_column(
        SAEnum(s.CustomerTypes),
        nullable=False,
        default=s.CustomerTypes.RESIDENTIAL,
        info={"searchable": True},
    )

    # Contact. For commercial accounts this is the primary contact person.
    first_name: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    last_name: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    email: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    phone: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})

    # Billing / mailing address.
    street_address: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    town: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    state: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    postal_code: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})

    notes: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # Commercial-only fields. Null for residential accounts.
    business_name: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    tax_id: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": False})
    payment_terms_days: Mapped[int | None] = mapped_column(Integer, nullable=True, info={"searchable": True})
    purchase_order_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    tanks: Mapped[list["Tanks"]] = relationship(
        "Tanks",
        back_populates="customer",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    orders: Mapped[list["DeliveryOrders"]] = relationship(
        "DeliveryOrders",
        back_populates="customer",
        passive_deletes="all",
        lazy="raise",
    )
    invoices: Mapped[list["Invoices"]] = relationship(
        "Invoices",
        back_populates="customer",
        passive_deletes="all",
        lazy="raise",
    )

    __table_args__ = (
        Index("ix_customers__last_name", "last_name"),
        Index("ix_customers__town", "town"),
        Index("ix_customers__business_name", "business_name"),
        Index("ix_customers__customer_type", "customer_type"),
        {
            "info": {
                "searchable": True,
                "default_search": [
                    "first_name",
                    "last_name",
                    "business_name",
                    "email",
                    "phone",
                    "street_address",
                    "town",
                ],
                "default_sort": "last_name",
            }
        },
    )
