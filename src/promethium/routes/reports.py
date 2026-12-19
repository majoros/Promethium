from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require
from ..database.engine import get_db
from ..managers import ReportManager
from .. import schemas as s

reports_router = APIRouter(tags=["Reports"], dependencies=[Depends(require("can_view_reports"))])


@reports_router.get(
    "/api/v1/reports/deliveries",
    response_model=s.PromethiumResponse[s.DeliveriesReport],
    summary="Deliveries by period",
    description="Completed deliveries, gallons and sales over a date range, bucketed by day, week or month. "
    "Defaults to the last 30 days",
)
async def get_deliveries_report(
    request: Request,
    start_on: Optional[date] = None,
    end_on: Optional[date] = None,
    group_by: s.ReportPeriods = s.ReportPeriods.DAY,
    db: AsyncSession = Depends(get_db),
):
    rm = ReportManager(db)
    ret = await rm.deliveries(start_on=start_on, end_on=end_on, group_by=group_by)
    return s.PromethiumResponse[s.DeliveriesReport](data=ret)


@reports_router.get(
    "/api/v1/reports/driver_activity",
    response_model=s.PromethiumResponse[s.DriverActivityReport],
    summary="Driver activity",
    description="Completed deliveries, gallons and sales per driver over a date range. Defaults to the last 30 days",
)
async def get_driver_activity_report(
    request: Request,
    start_on: Optional[date] = None,
    end_on: Optional[date] = None,
    db: AsyncSession = Depends(get_db),
):
    rm = ReportManager(db)
    ret = await rm.driver_activity(start_on=start_on, end_on=end_on)
    return s.PromethiumResponse[s.DriverActivityReport](data=ret)


@reports_router.get(
    "/api/v1/reports/receivables",
    response_model=s.PromethiumResponse[s.ReceivablesReport],
    summary="Outstanding balances",
    description="Open invoice balances per customer with an aging summary, as of a date. Defaults to today",
)
async def get_receivables_report(
    request: Request,
    as_of: Optional[date] = None,
    db: AsyncSession = Depends(get_db),
):
    rm = ReportManager(db)
    ret = await rm.receivables(as_of=as_of)
    return s.PromethiumResponse[s.ReceivablesReport](data=ret)


@reports_router.get(
    "/api/v1/reports/refill_projection",
    response_model=s.PromethiumResponse[s.RefillProjectionReport],
    summary="Customers due for refill",
    description="Tanks projected to need oil within the horizon, with the estimated gallons and any order already open",
)
async def get_refill_projection_report(
    request: Request,
    as_of: Optional[date] = None,
    within_days: int = Query(default=14, ge=0, le=365),
    db: AsyncSession = Depends(get_db),
):
    rm = ReportManager(db)
    ret = await rm.refill_projection(as_of=as_of, within_days=within_days)
    return s.PromethiumResponse[s.RefillProjectionReport](data=ret)
