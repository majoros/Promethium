from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require
from ..database.engine import get_db
from ..managers import TruckManager
from .. import schemas as s

trucks_router = APIRouter(tags=["Trucks"], dependencies=[Depends(require("can_manage_trucks"))])


@trucks_router.get(
    "/api/v1/trucks/truck",
    response_model=s.PromethiumResponse[Optional[s.Truck]],
    summary="Get truck",
    description="Retrieve a truck by its PID",
)
async def get_truck(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    ret = await trm.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.Truck]](data=ret)


@trucks_router.get(
    "/api/v1/trucks/truck/by_number",
    response_model=s.PromethiumResponse[Optional[s.Truck]],
    summary="Get truck by number",
    description="Retrieve a truck by its fleet number",
)
async def get_truck_by_number(request: Request, truck_number: str, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    ret = await trm.get_by_truck_number(truck_number)
    return s.PromethiumResponse[Optional[s.Truck]](data=ret)


@trucks_router.get(
    "/api/v1/trucks/trucks",
    response_model=s.PromethiumResponse[List[s.Truck]],
    summary="List trucks",
    description="Search and list trucks with optional filters",
)
async def get_trucks(
    request: Request,
    search_options: s.TruckSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    trm = TruckManager(db)
    ttl, ret = await trm.search(search_options)
    return s.PromethiumResponse[List[s.Truck]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@trucks_router.get(
    "/api/v1/trucks/trucks/active",
    response_model=s.PromethiumResponse[List[s.Truck]],
    summary="List active trucks",
    description="Trucks in service that can be assigned to deliveries",
)
async def get_active_trucks(request: Request, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    ret = await trm.get_active()
    return s.PromethiumResponse[List[s.Truck]](data=ret)


@trucks_router.post(
    "/api/v1/trucks/truck",
    response_model=s.PromethiumResponse[s.Truck],
    summary="Create truck",
    description="Add a truck to the fleet",
)
async def create_truck(request: Request, truck_data: s.TruckCreate, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    new_truck = await trm.create(truck_data)
    return s.PromethiumResponse[s.Truck](data=new_truck)


@trucks_router.patch(
    "/api/v1/trucks/truck",
    response_model=s.PromethiumResponse[s.Truck],
    summary="Update truck",
    description="Update an existing truck by PID",
)
async def update_truck(request: Request, pid: UUID, truck_data: s.TruckUpdate, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    updated_truck = await trm.update(pid=pid, data=truck_data)
    return s.PromethiumResponse[s.Truck](data=updated_truck)


@trucks_router.delete(
    "/api/v1/trucks/truck",
    response_model=s.PromethiumResponse[bool],
    summary="Delete truck",
    description="Delete a truck by PID. Past orders keep their history",
)
async def delete_truck(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    trm = TruckManager(db)
    ret = await trm.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
