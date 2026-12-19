from __future__ import annotations

import uuid
from datetime import date
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .base import CRUDBase
from .. import models as m
from ... import schemas as s

CLOSED_STATUSES = (s.InvoiceStatuses.PAID, s.InvoiceStatuses.VOID)


class CRUDInvoices(
    CRUDBase[s.Invoice, s.InvoiceDBCreate, s.InvoiceUpdate, s.InvoiceSearchOptions]
):
    global_search_columns = ("invoice_number", "notes")

    async def get_by_invoice_number(self, db: AsyncSession, invoice_number: str) -> Optional[s.Invoice]:
        """Get an invoice by its human-readable number."""
        stmt = select(self.model).where(self.model.invoice_number == invoice_number)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_order(self, db: AsyncSession, order_pid: uuid.UUID) -> Optional[s.Invoice]:
        """Get the invoice for a delivery order, if one exists."""
        stmt = select(self.model).where(self.model.order_pid == order_pid)
        result = await db.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_by_customer(
        self, db: AsyncSession, customer_pid: uuid.UUID, open_only: bool = False
    ) -> List[s.Invoice]:
        """Get a customer's invoices, newest first. ``open_only`` excludes paid and void."""
        stmt = select(self.model).where(self.model.customer_pid == customer_pid)
        if open_only:
            stmt = stmt.where(self.model.status.not_in(CLOSED_STATUSES))
        stmt = stmt.order_by(self.model.issued_on.desc(), self.model.created_at.desc())
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_open(self, db: AsyncSession) -> List[s.Invoice]:
        """Get every invoice that still has a balance, oldest due first."""
        stmt = (
            select(self.model)
            .where(self.model.status.not_in(CLOSED_STATUSES))
            .order_by(self.model.due_on, self.model.issued_on)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())

    async def get_overdue(self, db: AsyncSession, as_of: Optional[date] = None) -> List[s.Invoice]:
        """Get open invoices whose due date has passed, oldest due first."""
        as_of = as_of or date.today()
        stmt = (
            select(self.model)
            .where(
                self.model.status.not_in(CLOSED_STATUSES),
                self.model.due_on < as_of,
            )
            .order_by(self.model.due_on, self.model.issued_on)
        )
        result = await db.execute(stmt)
        return self._convert(result.scalars().all())


invoices = CRUDInvoices(m.Invoices, s.Invoice)
