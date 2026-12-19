from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user, require
from ..database.engine import get_db
from ..managers import PaymentManager
from .. import schemas as s

payments_router = APIRouter(tags=["Payments"], dependencies=[Depends(require("can_manage_invoices"))])


@payments_router.get(
    "/api/v1/payments/payment",
    response_model=s.PromethiumResponse[Optional[s.Payment]],
    summary="Get payment",
    description="Retrieve a payment by its PID",
)
async def get_payment(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    pm = PaymentManager(db)
    ret = await pm.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.Payment]](data=ret)


@payments_router.get(
    "/api/v1/payments/payments",
    response_model=s.PromethiumResponse[List[s.Payment]],
    summary="List payments",
    description="Search and list payments with optional filters",
)
async def get_payments(
    request: Request,
    search_options: s.PaymentSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    pm = PaymentManager(db)
    ttl, ret = await pm.search(search_options)
    return s.PromethiumResponse[List[s.Payment]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@payments_router.get(
    "/api/v1/payments/payments/by_invoice",
    response_model=s.PromethiumResponse[List[s.Payment]],
    summary="List an invoice's payments",
    description="All payments applied to one invoice, oldest first",
)
async def get_payments_by_invoice(request: Request, invoice_pid: UUID, db: AsyncSession = Depends(get_db)):
    pm = PaymentManager(db)
    ret = await pm.get_by_invoice(invoice_pid)
    return s.PromethiumResponse[List[s.Payment]](data=ret)


@payments_router.get(
    "/api/v1/payments/payments/received",
    response_model=s.PromethiumResponse[List[s.Payment]],
    summary="List payments received",
    description="Payments received within an inclusive date range",
)
async def get_payments_received(
    request: Request, start_on: date, end_on: date, db: AsyncSession = Depends(get_db)
):
    pm = PaymentManager(db)
    ret = await pm.get_paid_between(start_on, end_on)
    return s.PromethiumResponse[List[s.Payment]](data=ret)


@payments_router.post(
    "/api/v1/payments/payment",
    response_model=s.PromethiumResponse[s.Payment],
    summary="Record payment",
    description="Apply a payment to an open invoice and refresh its status",
)
async def create_payment(
    request: Request,
    payment_data: s.PaymentCreate,
    user: s.User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    pm = PaymentManager(db)
    new_payment = await pm.create(payment_data, recorded_by_pid=user.pid)
    return s.PromethiumResponse[s.Payment](data=new_payment)


@payments_router.patch(
    "/api/v1/payments/payment",
    response_model=s.PromethiumResponse[s.Payment],
    summary="Update payment",
    description="Correct a payment's amount, method, date or reference",
)
async def update_payment(
    request: Request, pid: UUID, payment_data: s.PaymentUpdate, db: AsyncSession = Depends(get_db)
):
    pm = PaymentManager(db)
    updated_payment = await pm.update(pid=pid, data=payment_data)
    return s.PromethiumResponse[s.Payment](data=updated_payment)


@payments_router.delete(
    "/api/v1/payments/payment",
    response_model=s.PromethiumResponse[bool],
    summary="Delete payment",
    description="Remove a payment and refresh the invoice status",
)
async def delete_payment(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    pm = PaymentManager(db)
    ret = await pm.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
