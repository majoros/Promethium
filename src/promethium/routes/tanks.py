from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require
from ..database.engine import get_db
from ..managers import TankManager
from .. import schemas as s

tanks_router = APIRouter(tags=["Tanks"], dependencies=[Depends(require("can_manage_customers"))])


@tanks_router.get(
    "/api/v1/tanks/tank",
    response_model=s.PromethiumResponse[Optional[s.Tank]],
    summary="Get tank",
    description="Retrieve a tank by its PID",
)
async def get_tank(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    tm = TankManager(db)
    ret = await tm.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.Tank]](data=ret)


@tanks_router.get(
    "/api/v1/tanks/tanks",
    response_model=s.PromethiumResponse[List[s.Tank]],
    summary="List tanks",
    description="Search and list tanks with optional filters",
)
async def get_tanks(
    request: Request,
    search_options: s.TankSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    tm = TankManager(db)
    ttl, ret = await tm.search(search_options)
    return s.PromethiumResponse[List[s.Tank]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@tanks_router.get(
    "/api/v1/tanks/tanks/by_customer",
    response_model=s.PromethiumResponse[List[s.Tank]],
    summary="List a customer's tanks",
    description="List all tanks belonging to one customer",
)
async def get_tanks_by_customer(
    request: Request, customer_pid: UUID, enabled_only: bool = True, db: AsyncSession = Depends(get_db)
):
    tm = TankManager(db)
    ret = await tm.get_by_customer(customer_pid, enabled_only=enabled_only)
    return s.PromethiumResponse[List[s.Tank]](data=ret)


@tanks_router.get(
    "/api/v1/tanks/tanks/due_for_refill",
    response_model=s.PromethiumResponse[List[s.Tank]],
    summary="List tanks due for refill",
    description="Tanks whose projected refill date falls on or before as_of plus within_days, soonest first",
)
async def get_tanks_due_for_refill(
    request: Request,
    as_of: Optional[date] = None,
    within_days: int = Query(default=0, ge=0, le=365),
    db: AsyncSession = Depends(get_db),
):
    tm = TankManager(db)
    ret = await tm.get_due_for_refill(as_of=as_of, within_days=within_days)
    return s.PromethiumResponse[List[s.Tank]](data=ret)


@tanks_router.post(
    "/api/v1/tanks/tank",
    response_model=s.PromethiumResponse[s.Tank],
    summary="Create tank",
    description="Add a tank to a customer",
)
async def create_tank(request: Request, tank_data: s.TankCreate, db: AsyncSession = Depends(get_db)):
    tm = TankManager(db)
    new_tank = await tm.create(tank_data)
    return s.PromethiumResponse[s.Tank](data=new_tank)


@tanks_router.patch(
    "/api/v1/tanks/tank",
    response_model=s.PromethiumResponse[s.Tank],
    summary="Update tank",
    description="Update an existing tank by PID",
)
async def update_tank(request: Request, pid: UUID, tank_data: s.TankUpdate, db: AsyncSession = Depends(get_db)):
    tm = TankManager(db)
    updated_tank = await tm.update(pid=pid, data=tank_data)
    return s.PromethiumResponse[s.Tank](data=updated_tank)


@tanks_router.delete(
    "/api/v1/tanks/tank",
    response_model=s.PromethiumResponse[bool],
    summary="Delete tank",
    description="Delete a tank by PID. Refused while orders reference it",
)
async def delete_tank(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    tm = TankManager(db)
    ret = await tm.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
