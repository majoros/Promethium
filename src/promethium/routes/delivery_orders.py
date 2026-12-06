from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.engine import get_db
from ..managers import DeliveryOrderManager
from .. import schemas as s

delivery_orders_router = APIRouter(tags=["Delivery Orders"])


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-order",
    response_model=s.PromethiumResponse[Optional[s.DeliveryOrder]],
    summary="Get delivery order",
    description="Retrieve a delivery order by its PID, with customer, tank, driver and truck",
)
async def get_delivery_order(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    om = DeliveryOrderManager(db)
    ret = await om.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.DeliveryOrder]](data=ret)


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-order/by_number",
    response_model=s.PromethiumResponse[Optional[s.DeliveryOrder]],
    summary="Get delivery order by number",
    description="Retrieve a delivery order by its order number",
)
async def get_delivery_order_by_number(request: Request, order_number: str, db: AsyncSession = Depends(get_db)):
    om = DeliveryOrderManager(db)
    ret = await om.get_by_order_number(order_number)
    return s.PromethiumResponse[Optional[s.DeliveryOrder]](data=ret)


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-orders",
    response_model=s.PromethiumResponse[List[s.DeliveryOrder]],
    summary="List delivery orders",
    description="Search and list orders. Filter by status, driver_pid, customer_pid or a scheduled_on date range via the filters parameter",
)
async def get_delivery_orders(
    request: Request,
    search_options: s.DeliveryOrderSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    om = DeliveryOrderManager(db)
    ttl, ret = await om.search(search_options)
    return s.PromethiumResponse[List[s.DeliveryOrder]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-orders/by_customer",
    response_model=s.PromethiumResponse[List[s.DeliveryOrder]],
    summary="List a customer's orders",
    description="All orders for one customer, newest scheduled first",
)
async def get_delivery_orders_by_customer(request: Request, customer_pid: UUID, db: AsyncSession = Depends(get_db)):
    om = DeliveryOrderManager(db)
    ret = await om.get_by_customer(customer_pid)
    return s.PromethiumResponse[List[s.DeliveryOrder]](data=ret)


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-orders/by_driver",
    response_model=s.PromethiumResponse[List[s.DeliveryOrder]],
    summary="List a driver's orders",
    description="Orders assigned to a driver, optionally for one day and only open ones",
)
async def get_delivery_orders_by_driver(
    request: Request,
    driver_pid: UUID,
    scheduled_on: Optional[date] = None,
    open_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    om = DeliveryOrderManager(db)
    ret = await om.get_by_driver(driver_pid, scheduled_on=scheduled_on, open_only=open_only)
    return s.PromethiumResponse[List[s.DeliveryOrder]](data=ret)


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-orders/scheduled",
    response_model=s.PromethiumResponse[List[s.DeliveryOrder]],
    summary="List scheduled orders",
    description="Orders scheduled within an inclusive date range",
)
async def get_scheduled_delivery_orders(
    request: Request,
    start_on: date,
    end_on: date,
    open_only: bool = True,
    db: AsyncSession = Depends(get_db),
):
    om = DeliveryOrderManager(db)
    ret = await om.get_scheduled_between(start_on, end_on, open_only=open_only)
    return s.PromethiumResponse[List[s.DeliveryOrder]](data=ret)


@delivery_orders_router.get(
    "/api/v1/delivery-orders/delivery-orders/delivered",
    response_model=s.PromethiumResponse[List[s.DeliveryOrder]],
    summary="List completed deliveries",
    description="Deliveries completed within an inclusive date range",
)
async def get_delivered_orders(
    request: Request, start_on: date, end_on: date, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    ret = await om.get_delivered_between(start_on, end_on)
    return s.PromethiumResponse[List[s.DeliveryOrder]](data=ret)


@delivery_orders_router.post(
    "/api/v1/delivery-orders/delivery-order",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Create delivery order",
    description="Create a new delivery order for one of the customer's tanks",
)
async def create_delivery_order(
    request: Request, order_data: s.DeliveryOrderCreate, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    new_order = await om.create(order_data)
    return s.PromethiumResponse[s.DeliveryOrder](data=new_order)


@delivery_orders_router.patch(
    "/api/v1/delivery-orders/delivery-order",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Update delivery order",
    description="Edit an open order's details. Status changes use the schedule, dispatch, complete and cancel endpoints",
)
async def update_delivery_order(
    request: Request, pid: UUID, order_data: s.DeliveryOrderUpdate, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    updated_order = await om.update(pid=pid, data=order_data)
    return s.PromethiumResponse[s.DeliveryOrder](data=updated_order)


@delivery_orders_router.post(
    "/api/v1/delivery-orders/delivery-order/schedule",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Schedule delivery order",
    description="Assign a day, driver and truck. Moves PENDING to SCHEDULED or re-plans a SCHEDULED order",
)
async def schedule_delivery_order(
    request: Request, pid: UUID, schedule_data: s.DeliveryOrderSchedule, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    ret = await om.schedule(
        pid, schedule_data.scheduled_on, schedule_data.driver_pid, schedule_data.truck_pid
    )
    return s.PromethiumResponse[s.DeliveryOrder](data=ret)


@delivery_orders_router.post(
    "/api/v1/delivery-orders/delivery-order/dispatch",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Dispatch delivery order",
    description="Mark the driver as on the road. Moves SCHEDULED to DISPATCHED",
)
async def dispatch_delivery_order(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    om = DeliveryOrderManager(db)
    ret = await om.dispatch(pid)
    return s.PromethiumResponse[s.DeliveryOrder](data=ret)


@delivery_orders_router.post(
    "/api/v1/delivery-orders/delivery-order/complete",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Complete delivery order",
    description="Record gallons delivered. Moves DISPATCHED to DELIVERED, updates the tank and raises the invoice",
)
async def complete_delivery_order(
    request: Request, pid: UUID, complete_data: s.DeliveryOrderComplete, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    ret = await om.complete(
        pid,
        delivered_gallons=complete_data.delivered_gallons,
        delivered_at=complete_data.delivered_at,
        delivery_notes=complete_data.delivery_notes,
        create_invoice=complete_data.create_invoice,
    )
    return s.PromethiumResponse[s.DeliveryOrder](data=ret)


@delivery_orders_router.post(
    "/api/v1/delivery-orders/delivery-order/cancel",
    response_model=s.PromethiumResponse[s.DeliveryOrder],
    summary="Cancel delivery order",
    description="Cancel an open order",
)
async def cancel_delivery_order(
    request: Request, pid: UUID, cancel_data: s.DeliveryOrderCancel, db: AsyncSession = Depends(get_db)
):
    om = DeliveryOrderManager(db)
    ret = await om.cancel(pid, reason=cancel_data.reason)
    return s.PromethiumResponse[s.DeliveryOrder](data=ret)


@delivery_orders_router.delete(
    "/api/v1/delivery-orders/delivery-order",
    response_model=s.PromethiumResponse[bool],
    summary="Delete delivery order",
    description="Delete a PENDING or CANCELLED order by PID",
)
async def delete_delivery_order(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    om = DeliveryOrderManager(db)
    ret = await om.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
