import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .customers import CustomerFactory
from .. import schemas as s, exceptions as exp
from ..database import crud as c

CLOSED_STATUSES = (s.InvoiceStatuses.PAID, s.InvoiceStatuses.VOID)


def generate_invoice_number() -> str:
    return f"INV-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


class InvoiceFactory(
    BaseManager[c.CRUDInvoices, s.InvoiceCreate, s.InvoiceDBCreate, s.InvoiceUpdate, s.Invoice]
):
    object_name = "Invoice"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    # -----------------------------
    # Balance helpers (invoice.payments is loaded with the invoice)
    # -----------------------------
    @staticmethod
    def amount_paid(invoice: s.Invoice) -> Decimal:
        return sum((p.amount for p in invoice.payments), Decimal("0.00"))

    @classmethod
    def balance_due(cls, invoice: s.Invoice) -> Decimal:
        if invoice.status == s.InvoiceStatuses.VOID:
            return Decimal("0.00")
        return max(invoice.total - cls.amount_paid(invoice), Decimal("0.00"))

    @staticmethod
    def is_overdue(invoice: s.Invoice, as_of: Optional[date] = None) -> bool:
        return invoice.status not in CLOSED_STATUSES and invoice.due_on < (as_of or date.today())

    @classmethod
    def status_from_payments(cls, invoice: s.Invoice) -> s.InvoiceStatuses:
        if invoice.status == s.InvoiceStatuses.VOID:
            return s.InvoiceStatuses.VOID
        paid = cls.amount_paid(invoice)
        if paid <= 0:
            return s.InvoiceStatuses.OPEN
        if paid < invoice.total:
            return s.InvoiceStatuses.PARTIAL
        return s.InvoiceStatuses.PAID

    # -----------------------------
    # Reads
    # -----------------------------
    @err
    async def get_by_pid(self, pid: UUID) -> s.Invoice:
        return await super().get_by_pid(pid)

    @err
    async def get_by_invoice_number(self, invoice_number: str) -> Optional[s.Invoice]:
        return await c.invoices.get_by_invoice_number(db=self.db, invoice_number=invoice_number)

    @err
    async def get_by_order(self, order_pid: UUID) -> Optional[s.Invoice]:
        return await c.invoices.get_by_order(db=self.db, order_pid=order_pid)

    @err
    async def get_by_customer(self, customer_pid: UUID, open_only: bool = False) -> List[s.Invoice]:
        return await c.invoices.get_by_customer(db=self.db, customer_pid=customer_pid, open_only=open_only)

    @err
    async def get_open(self) -> List[s.Invoice]:
        return await c.invoices.get_open(db=self.db)

    @err
    async def get_overdue(self, as_of: Optional[date] = None) -> List[s.Invoice]:
        return await c.invoices.get_overdue(db=self.db, as_of=as_of)

    # -----------------------------
    # Writes
    # -----------------------------
    @err
    async def create(self, data: s.InvoiceCreate) -> s.Invoice:
        """
        Create an invoice. ``issued_on`` defaults to today, ``due_on`` to issued_on plus the
        customer's payment terms, and ``total`` is always subtotal plus tax.
        """
        customer = await c.customers.get_by_pid(db=self.db, pid=data.customer_pid)
        if data.order_pid is not None:
            existing = await c.invoices.get_by_order(db=self.db, order_pid=data.order_pid)
            if existing is not None:
                raise exp.PromethiumDuplicateError(
                    f"Order {data.order_pid} already has invoice {existing.invoice_number}.", self.object_name
                )

        issued_on = data.issued_on or date.today()
        due_on = data.due_on or issued_on + timedelta(days=CustomerFactory.payment_terms_days(customer))
        if due_on < issued_on:
            raise exp.PromethiumInvalidError("due_on cannot be before issued_on.", self.object_name)

        db_data = s.InvoiceDBCreate(
            **data.model_dump(exclude={"issued_on", "due_on"}),
            invoice_number=generate_invoice_number(),
            issued_on=issued_on,
            due_on=due_on,
            total=(data.subtotal + data.tax).quantize(Decimal("0.01")),
        )
        return await super().create(db_data)

    @err
    async def update(self, pid: UUID, data: s.InvoiceUpdate) -> s.Invoice:
        """
        Update due date, notes or amounts. Amounts cannot change once a payment has been
        applied. Status is derived from payments; use ``void`` to void an invoice.
        """
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)

        if changes.get("status") is not None:
            raise exp.PromethiumInvalidError(
                "Status follows payments; use void() to void an invoice.", self.object_name
            )
        if existing.status == s.InvoiceStatuses.VOID:
            raise exp.PromethiumInvalidStateError("A void invoice cannot be modified.", self.object_name)

        amount_fields = {"subtotal", "tax"} & set(changes)
        if amount_fields:
            if existing.payments:
                raise exp.PromethiumInvalidStateError(
                    "Amounts cannot change after a payment has been applied.", self.object_name
                )
            subtotal = changes.get("subtotal", existing.subtotal)
            tax = changes.get("tax", existing.tax)
            changes["total"] = (subtotal + tax).quantize(Decimal("0.01"))

        if changes.get("due_on") is not None and changes["due_on"] < existing.issued_on:
            raise exp.PromethiumInvalidError("due_on cannot be before issued_on.", self.object_name)

        return await c.invoices.update(self.db, pid=pid, obj_in=changes)

    @err
    async def void(self, pid: UUID, reason: Optional[str] = None) -> s.Invoice:
        existing = await self.get_by_pid(pid)
        if existing.status == s.InvoiceStatuses.PAID:
            raise exp.PromethiumInvalidStateError("A paid invoice cannot be voided.", self.object_name)
        if existing.payments:
            raise exp.PromethiumInvalidStateError(
                "Remove the payments before voiding this invoice.", self.object_name
            )
        changes = {"status": s.InvoiceStatuses.VOID}
        if reason:
            changes["notes"] = f"{existing.notes}\nVOID: {reason}" if existing.notes else f"VOID: {reason}"
        return await c.invoices.update(self.db, pid=pid, obj_in=changes)

    @err
    async def refresh_status(self, pid: UUID) -> s.Invoice:
        """Recompute OPEN / PARTIAL / PAID from the payments on file."""
        existing = await self.get_by_pid(pid)
        status = self.status_from_payments(existing)
        if status == existing.status:
            return existing
        return await c.invoices.update(self.db, pid=pid, obj_in={"status": status})

    @err
    async def delete(self, pid: UUID) -> bool:
        existing = await self.get_by_pid(pid)
        if existing.payments:
            raise exp.PromethiumInvalidStateError(
                "An invoice with payments cannot be deleted; void it instead.", self.object_name
            )
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.InvoiceSearchOptions) -> tuple[int, List[s.Invoice]]:
        return await super().search(search_options)


# Factory function is capital to mimic a class
def InvoiceManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return InvoiceFactory(c.invoices, db)
