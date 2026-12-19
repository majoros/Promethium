from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require
from ..database.engine import get_db
from ..managers import InvoiceManager
from .. import schemas as s

invoices_router = APIRouter(tags=["Invoices"], dependencies=[Depends(require("can_manage_invoices"))])


@invoices_router.get(
    "/api/v1/invoices/invoice",
    response_model=s.PromethiumResponse[Optional[s.Invoice]],
    summary="Get invoice",
    description="Retrieve an invoice by its PID, with payments",
)
async def get_invoice(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.Invoice]](data=ret)


@invoices_router.get(
    "/api/v1/invoices/invoice/by_number",
    response_model=s.PromethiumResponse[Optional[s.Invoice]],
    summary="Get invoice by number",
    description="Retrieve an invoice by its invoice number",
)
async def get_invoice_by_number(request: Request, invoice_number: str, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.get_by_invoice_number(invoice_number)
    return s.PromethiumResponse[Optional[s.Invoice]](data=ret)


@invoices_router.get(
    "/api/v1/invoices/invoice/by_order",
    response_model=s.PromethiumResponse[Optional[s.Invoice]],
    summary="Get invoice for an order",
    description="Retrieve the invoice raised for a delivery order, if any",
)
async def get_invoice_by_order(request: Request, order_pid: UUID, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.get_by_order(order_pid)
    return s.PromethiumResponse[Optional[s.Invoice]](data=ret)


@invoices_router.get(
    "/api/v1/invoices/invoices",
    response_model=s.PromethiumResponse[List[s.Invoice]],
    summary="List invoices",
    description="Search and list invoices with optional filters",
)
async def get_invoices(
    request: Request,
    search_options: s.InvoiceSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    im = InvoiceManager(db)
    ttl, ret = await im.search(search_options)
    return s.PromethiumResponse[List[s.Invoice]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@invoices_router.get(
    "/api/v1/invoices/invoices/by_customer",
    response_model=s.PromethiumResponse[List[s.Invoice]],
    summary="List a customer's invoices",
    description="Invoices for one customer, newest first. open_only excludes paid and void",
)
async def get_invoices_by_customer(
    request: Request, customer_pid: UUID, open_only: bool = False, db: AsyncSession = Depends(get_db)
):
    im = InvoiceManager(db)
    ret = await im.get_by_customer(customer_pid, open_only=open_only)
    return s.PromethiumResponse[List[s.Invoice]](data=ret)


@invoices_router.get(
    "/api/v1/invoices/invoices/open",
    response_model=s.PromethiumResponse[List[s.Invoice]],
    summary="List open invoices",
    description="Every invoice that still has a balance, oldest due first",
)
async def get_open_invoices(request: Request, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.get_open()
    return s.PromethiumResponse[List[s.Invoice]](data=ret)


@invoices_router.get(
    "/api/v1/invoices/invoices/overdue",
    response_model=s.PromethiumResponse[List[s.Invoice]],
    summary="List overdue invoices",
    description="Open invoices whose due date has passed as of the given date (default today)",
)
async def get_overdue_invoices(request: Request, as_of: Optional[date] = None, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.get_overdue(as_of=as_of)
    return s.PromethiumResponse[List[s.Invoice]](data=ret)


@invoices_router.post(
    "/api/v1/invoices/invoice",
    response_model=s.PromethiumResponse[s.Invoice],
    summary="Create invoice",
    description="Create an invoice. Due date defaults from the customer's payment terms",
)
async def create_invoice(request: Request, invoice_data: s.InvoiceCreate, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    new_invoice = await im.create(invoice_data)
    return s.PromethiumResponse[s.Invoice](data=new_invoice)


@invoices_router.patch(
    "/api/v1/invoices/invoice",
    response_model=s.PromethiumResponse[s.Invoice],
    summary="Update invoice",
    description="Update due date, notes or amounts (amounts only before any payment)",
)
async def update_invoice(
    request: Request, pid: UUID, invoice_data: s.InvoiceUpdate, db: AsyncSession = Depends(get_db)
):
    im = InvoiceManager(db)
    updated_invoice = await im.update(pid=pid, data=invoice_data)
    return s.PromethiumResponse[s.Invoice](data=updated_invoice)


@invoices_router.post(
    "/api/v1/invoices/invoice/void",
    response_model=s.PromethiumResponse[s.Invoice],
    summary="Void invoice",
    description="Void an unpaid invoice that has no payments",
)
async def void_invoice(request: Request, pid: UUID, void_data: s.InvoiceVoid, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.void(pid, reason=void_data.reason)
    return s.PromethiumResponse[s.Invoice](data=ret)


@invoices_router.delete(
    "/api/v1/invoices/invoice",
    response_model=s.PromethiumResponse[bool],
    summary="Delete invoice",
    description="Delete an invoice that has no payments",
)
async def delete_invoice(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    im = InvoiceManager(db)
    ret = await im.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
