from __future__ import annotations

import uuid
from datetime import date
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDDeliveryOrders(
    CRUDBase[s.DeliveryOrder, s.DeliveryOrderDBCreate, s.DeliveryOrderUpdate, s.DeliveryOrderSearchOptions]
):
    global_search_columns = ("order_number", "delivery_notes")
    owner_column = "driver_pid"

    async def get_by_order_number(self, db: AsyncSession, order_number: str) -> Optional[s.DeliveryOrder]:
        """Get an order by its human-readable number."""
        stmt = select(self.model).where(self.model.order_number == order_number)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_customer(self, db: AsyncSession, customer_pid: uuid.UUID) -> List[s.DeliveryOrder]:
        """Get all orders for a customer, newest scheduled first."""
        stmt = (
            select(self.model)
            .where(self.model.customer_pid == customer_pid)
            .order_by(self.model.scheduled_on.desc().nulls_last(), self.model.created_at.desc())
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_by_tank(self, db: AsyncSession, tank_pid: uuid.UUID) -> List[s.DeliveryOrder]:
        """Get all orders delivered or scheduled to a tank, newest first."""
        stmt = (
            select(self.model)
            .where(self.model.tank_pid == tank_pid)
            .order_by(self.model.scheduled_on.desc().nulls_last(), self.model.created_at.desc())
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_by_driver(
        self,
        db: AsyncSession,
        driver_pid: uuid.UUID,
        scheduled_on: Optional[date] = None,
        statuses: Optional[List[s.OrderStatuses]] = None,
    ) -> List[s.DeliveryOrder]:
        """Get a driver's orders, optionally for one day and/or a set of statuses."""
        stmt = select(self.model).where(self.model.driver_pid == driver_pid)
        if scheduled_on is not None:
            stmt = stmt.where(self.model.scheduled_on == scheduled_on)
        if statuses:
            stmt = stmt.where(self.model.status.in_(statuses))
        stmt = stmt.order_by(self.model.scheduled_on, self.model.created_at)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_by_status(self, db: AsyncSession, status: s.OrderStatuses) -> List[s.DeliveryOrder]:
        """Get all orders in one status, soonest scheduled first."""
        stmt = (
            select(self.model)
            .where(self.model.status == status)
            .order_by(self.model.scheduled_on.asc().nulls_last(), self.model.created_at)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_scheduled_between(
        self,
        db: AsyncSession,
        start_on: date,
        end_on: date,
        statuses: Optional[List[s.OrderStatuses]] = None,
    ) -> List[s.DeliveryOrder]:
        """Get orders scheduled within an inclusive date range."""
        stmt = select(self.model).where(
            self.model.scheduled_on >= start_on,
            self.model.scheduled_on <= end_on,
        )
        if statuses:
            stmt = stmt.where(self.model.status.in_(statuses))
        stmt = stmt.order_by(self.model.scheduled_on, self.model.created_at)
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_delivered_between(
        self, db: AsyncSession, start_on: date, end_on: date
    ) -> List[s.DeliveryOrder]:
        """Get completed deliveries whose delivery timestamp falls in an inclusive date range."""
        stmt = (
            select(self.model)
            .where(
                self.model.status == s.OrderStatuses.DELIVERED,
                self.model.delivered_at.is_not(None),
                self.model.delivered_at >= start_on,
                self.model.delivered_at < date.fromordinal(end_on.toordinal() + 1),
            )
            .order_by(self.model.delivered_at)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


delivery_orders = CRUDDeliveryOrders(m.DeliveryOrders, s.DeliveryOrder)
