from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require
from ..database.engine import get_db
from ..managers import CustomerManager
from .. import schemas as s

customers_router = APIRouter(tags=["Customers"], dependencies=[Depends(require("can_manage_customers"))])


@customers_router.get(
    "/api/v1/customers/customer",
    response_model=s.PromethiumResponse[Optional[s.Customer]],
    summary="Get customer",
    description="Retrieve a customer by its PID, with tanks",
)
async def get_customer(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    cm = CustomerManager(db)
    ret = await cm.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.Customer]](data=ret)


@customers_router.get(
    "/api/v1/customers/customer/by_email",
    response_model=s.PromethiumResponse[Optional[s.Customer]],
    summary="Get customer by email",
    description="Retrieve a customer by contact email",
)
async def get_customer_by_email(request: Request, email: str, db: AsyncSession = Depends(get_db)):
    cm = CustomerManager(db)
    ret = await cm.get_by_email(email)
    return s.PromethiumResponse[Optional[s.Customer]](data=ret)


@customers_router.get(
    "/api/v1/customers/customers",
    response_model=s.PromethiumResponse[List[s.Customer]],
    summary="List customers",
    description="Search and list customers. Filter by name, address, town or type via the filters parameter",
)
async def get_customers(
    request: Request,
    search_options: s.CustomerSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    cm = CustomerManager(db)
    ttl, ret = await cm.search(search_options)
    return s.PromethiumResponse[List[s.Customer]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@customers_router.get(
    "/api/v1/customers/customers/by_type",
    response_model=s.PromethiumResponse[List[s.Customer]],
    summary="List customers by type",
    description="List residential or commercial customers",
)
async def get_customers_by_type(
    request: Request, customer_type: s.CustomerTypes, enabled_only: bool = True, db: AsyncSession = Depends(get_db)
):
    cm = CustomerManager(db)
    ret = await cm.get_by_type(customer_type, enabled_only=enabled_only)
    return s.PromethiumResponse[List[s.Customer]](data=ret)


@customers_router.get(
    "/api/v1/customers/customers/by_town",
    response_model=s.PromethiumResponse[List[s.Customer]],
    summary="List customers by town",
    description="List customers whose billing town matches",
)
async def get_customers_by_town(
    request: Request, town: str, enabled_only: bool = True, db: AsyncSession = Depends(get_db)
):
    cm = CustomerManager(db)
    ret = await cm.get_by_town(town, enabled_only=enabled_only)
    return s.PromethiumResponse[List[s.Customer]](data=ret)


@customers_router.post(
    "/api/v1/customers/customer",
    response_model=s.PromethiumResponse[s.Customer],
    summary="Create customer",
    description="Create a new customer",
)
async def create_customer(request: Request, customer_data: s.CustomerCreate, db: AsyncSession = Depends(get_db)):
    cm = CustomerManager(db)
    new_customer = await cm.create(customer_data)
    return s.PromethiumResponse[s.Customer](data=new_customer)


@customers_router.patch(
    "/api/v1/customers/customer",
    response_model=s.PromethiumResponse[s.Customer],
    summary="Update customer",
    description="Update an existing customer by PID",
)
async def update_customer(
    request: Request, pid: UUID, customer_data: s.CustomerUpdate, db: AsyncSession = Depends(get_db)
):
    cm = CustomerManager(db)
    updated_customer = await cm.update(pid=pid, data=customer_data)
    return s.PromethiumResponse[s.Customer](data=updated_customer)


@customers_router.delete(
    "/api/v1/customers/customer",
    response_model=s.PromethiumResponse[bool],
    summary="Delete customer",
    description="Delete a customer and its tanks. Refused while orders or invoices reference it",
)
async def delete_customer(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    cm = CustomerManager(db)
    ret = await cm.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
