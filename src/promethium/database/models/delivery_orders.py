from __future__ import annotations

import uuid
from datetime import date, datetime as dt
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasPid, HasTimestamps
from ... import schemas as s


class DeliveryOrders(HasPid, HasTimestamps, PromethiumBase):
    """Delivery orders. Each order delivers to one tank."""

    order_number: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})

    order_type: Mapped[s.OrderTypes] = mapped_column(
        SAEnum(s.OrderTypes),
        nullable=False,
        default=s.OrderTypes.WILL_CALL,
        info={"searchable": True},
    )
    status: Mapped[s.OrderStatuses] = mapped_column(
        SAEnum(s.OrderStatuses),
        nullable=False,
        default=s.OrderStatuses.PENDING,
        info={"searchable": True},
    )

    # Foreign Keys
    customer_pid: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.pid", ondelete="RESTRICT"),
        nullable=False,
        info={"searchable": True},
    )
    tank_pid: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("tanks.pid", ondelete="RESTRICT"),
        nullable=False,
        info={"searchable": True},
    )
    driver_pid: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.pid", ondelete="SET NULL"),
        nullable=True,
        info={"searchable": True},
    )
    truck_pid: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("trucks.pid", ondelete="SET NULL"),
        nullable=True,
        info={"searchable": True},
    )
    created_by_pid: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.pid", ondelete="SET NULL"),
        nullable=True,
        info={"searchable": True},
    )

    # Quantities and pricing
    requested_gallons: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, info={"searchable": True})
    delivered_gallons: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True, info={"searchable": True})
    price_per_gallon: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False, info={"searchable": True})

    # Scheduling
    scheduled_on: Mapped[date | None] = mapped_column(Date, nullable=True, info={"searchable": True})
    delivered_at: Mapped[dt | None] = mapped_column(DateTime(timezone=True), nullable=True, info={"searchable": True})
    delivery_notes: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    customer: Mapped["Customers"] = relationship(
        "Customers",
        back_populates="orders",
        lazy="selectin",
        uselist=False,
    )
    tank: Mapped["Tanks"] = relationship(
        "Tanks",
        back_populates="orders",
        lazy="selectin",
        uselist=False,
    )
    driver: Mapped["Users | None"] = relationship(
        "Users",
        back_populates="assigned_orders",
        foreign_keys=lambda: [DeliveryOrders.driver_pid],
        lazy="selectin",
        uselist=False,
    )
    truck: Mapped["Trucks | None"] = relationship(
        "Trucks",
        back_populates="orders",
        lazy="selectin",
        uselist=False,
    )
    created_by: Mapped["Users | None"] = relationship(
        "Users",
        foreign_keys=lambda: [DeliveryOrders.created_by_pid],
        lazy="selectin",
        uselist=False,
    )
    invoice: Mapped["Invoices | None"] = relationship(
        "Invoices",
        back_populates="order",
        lazy="raise",
        uselist=False,
    )

    __table_args__ = (
        Index("ix_delivery_orders__order_number", "order_number", unique=True),
        Index("ix_delivery_orders__customer_pid", "customer_pid"),
        Index("ix_delivery_orders__tank_pid", "tank_pid"),
        Index("ix_delivery_orders__driver_pid", "driver_pid"),
        Index("ix_delivery_orders__truck_pid", "truck_pid"),
        Index("ix_delivery_orders__status", "status"),
        Index("ix_delivery_orders__scheduled_on", "scheduled_on"),
        CheckConstraint("requested_gallons > 0", name="delivery_order_requested_positive_chk_1"),
        CheckConstraint(
            "delivered_gallons IS NULL OR delivered_gallons >= 0",
            name="delivery_order_delivered_non_negative_chk_1",
        ),
        CheckConstraint("price_per_gallon >= 0", name="delivery_order_price_non_negative_chk_1"),
        {
            "info": {
                "searchable": True,
                "default_search": ["order_number", "delivery_notes"],
                "default_sort": "scheduled_on",
                "default_sort_desc": True,
            }
        },
    )
