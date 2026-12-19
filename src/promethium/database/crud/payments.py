from __future__ import annotations

import uuid
from datetime import date
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s


class CRUDPayments(
    CRUDBase[s.Payment, s.PaymentDBCreate, s.PaymentUpdate, s.PaymentSearchOptions]
):
    global_search_columns = ("reference", "notes")

    async def get_by_invoice(self, db: AsyncSession, invoice_pid: uuid.UUID) -> List[s.Payment]:
        """Get all payments applied to an invoice, oldest first."""
        stmt = (
            select(self.model)
            .where(self.model.invoice_pid == invoice_pid)
            .order_by(self.model.paid_on, self.model.created_at)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_paid_between(self, db: AsyncSession, start_on: date, end_on: date) -> List[s.Payment]:
        """Get payments received within an inclusive date range."""
        stmt = (
            select(self.model)
            .where(self.model.paid_on >= start_on, self.model.paid_on <= end_on)
            .order_by(self.model.paid_on, self.model.created_at)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


payments = CRUDPayments(m.Payments, s.Payment)
