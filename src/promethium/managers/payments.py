from datetime import date
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .invoices import CLOSED_STATUSES, InvoiceFactory, InvoiceManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c


class PaymentFactory(
    BaseManager[c.CRUDPayments, s.PaymentCreate, s.PaymentDBCreate, s.PaymentUpdate, s.Payment]
):
    object_name = "Payment"

    def __init__(self, model: Type[ModelManager], db: AsyncSession, im: Optional[InvoiceFactory] = None):
        self.im = im if im else InvoiceManager(db=db)
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @err
    async def get_by_pid(self, pid: UUID) -> s.Payment:
        return await super().get_by_pid(pid)

    @err
    async def get_by_invoice(self, invoice_pid: UUID) -> List[s.Payment]:
        return await c.payments.get_by_invoice(db=self.db, invoice_pid=invoice_pid)

    @err
    async def get_paid_between(self, start_on: date, end_on: date) -> List[s.Payment]:
        return await c.payments.get_paid_between(db=self.db, start_on=start_on, end_on=end_on)

    @err
    async def create(self, data: s.PaymentCreate, recorded_by_pid: Optional[UUID] = None) -> s.Payment:
        """Apply a payment to an open invoice and refresh the invoice status."""
        invoice = await self.im.get_by_pid(data.invoice_pid)
        if invoice.status in CLOSED_STATUSES:
            raise exp.PromethiumInvalidStateError(
                f"Invoice {invoice.invoice_number} is {invoice.status.value.lower()} and cannot take payments.",
                self.object_name,
            )
        balance = InvoiceFactory.balance_due(invoice)
        if data.amount > balance:
            raise exp.PromethiumInvalidError(
                f"Payment of {data.amount} exceeds the balance due of {balance}.", self.object_name
            )
        paid_on = data.paid_on or date.today()
        if paid_on > date.today():
            raise exp.PromethiumInvalidError("paid_on cannot be in the future.", self.object_name)

        db_data = s.PaymentDBCreate(
            **data.model_dump(exclude={"paid_on"}),
            paid_on=paid_on,
            recorded_by_pid=recorded_by_pid,
        )
        payment = await super().create(db_data)
        await self.im.refresh_status(invoice.pid)
        return payment

    @err
    async def update(self, pid: UUID, data: s.PaymentUpdate) -> s.Payment:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)
        if "amount" in changes and changes["amount"] is not None:
            invoice = await self.im.get_by_pid(existing.invoice_pid)
            others = InvoiceFactory.amount_paid(invoice) - existing.amount
            if others + changes["amount"] > invoice.total:
                raise exp.PromethiumInvalidError(
                    "Updated amount would exceed the invoice total.", self.object_name
                )
        if changes.get("paid_on") is not None and changes["paid_on"] > date.today():
            raise exp.PromethiumInvalidError("paid_on cannot be in the future.", self.object_name)
        payment = await super().update(pid, s.PaymentUpdate(**changes))
        await self.im.refresh_status(existing.invoice_pid)
        return payment

    @err
    async def delete(self, pid: UUID) -> bool:
        """Remove a payment and refresh the invoice status."""
        existing = await self.get_by_pid(pid)
        result = await super().delete(pid)
        await self.im.refresh_status(existing.invoice_pid)
        return result

    @err
    async def search(self, search_options: s.PaymentSearchOptions) -> tuple[int, List[s.Payment]]:
        return await super().search(search_options)


# Factory function is capital to mimic a class
def PaymentManager(db: AsyncSession, im: Optional[InvoiceFactory] = None):  # noqa NOSONAR(S1542)
    return PaymentFactory(c.payments, db, im)
