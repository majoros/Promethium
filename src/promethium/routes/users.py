from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user, forbid_unless, require
from ..database.engine import get_db
from ..managers import UserManager
from ..managers.users import policy_for
from .. import schemas as s

users_router = APIRouter(tags=["Users"], dependencies=[Depends(current_user)])


@users_router.get(
    "/api/v1/users/user",
    response_model=s.PromethiumResponse[Optional[s.User]],
    summary="Get user",
    description="Retrieve a user by its PID",
)
async def get_user(
    request: Request, pid: UUID, user: s.User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    forbid_unless(policy_for(user).can_manage_users() or pid == user.pid)
    um = UserManager(db)
    ret = await um.get_by_pid(pid)
    return s.PromethiumResponse[Optional[s.User]](data=ret)


@users_router.get(
    "/api/v1/users/user/by_email",
    response_model=s.PromethiumResponse[Optional[s.User]],
    summary="Get user by email",
    description="Retrieve a user by login email",
)
async def get_user_by_email(
    request: Request, email: str, user: s.User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    forbid_unless(policy_for(user).can_manage_users() or email.lower() == user.email)
    um = UserManager(db)
    ret = await um.get_by_email(email)
    return s.PromethiumResponse[Optional[s.User]](data=ret)


@users_router.get(
    "/api/v1/users/users",
    response_model=s.PromethiumResponse[List[s.User]],
    summary="List users",
    description="Search and list users with optional filters",
    dependencies=[Depends(require("can_manage_users"))],
)
async def get_users(
    request: Request,
    search_options: s.UserSearchOptions = Query(),
    db: AsyncSession = Depends(get_db),
):
    um = UserManager(db)
    ttl, ret = await um.search(search_options)
    return s.PromethiumResponse[List[s.User]](data=ret, meta=s.ResponseMeta(total_row_count=ttl))


@users_router.get(
    "/api/v1/users/drivers",
    response_model=s.PromethiumResponse[List[s.User]],
    summary="List drivers",
    description="List users with the driver role who can be assigned deliveries",
)
async def get_drivers(request: Request, enabled_only: bool = True, db: AsyncSession = Depends(get_db)):
    um = UserManager(db)
    ret = await um.get_drivers(enabled_only=enabled_only)
    return s.PromethiumResponse[List[s.User]](data=ret)


@users_router.post(
    "/api/v1/users/user",
    response_model=s.PromethiumResponse[s.User],
    summary="Create user",
    description="Create a new user",
    dependencies=[Depends(require("can_manage_users"))],
)
async def create_user(request: Request, user_data: s.UserCreate, db: AsyncSession = Depends(get_db)):
    um = UserManager(db)
    new_user = await um.create(user_data)
    return s.PromethiumResponse[s.User](data=new_user)


@users_router.patch(
    "/api/v1/users/user",
    response_model=s.PromethiumResponse[s.User],
    summary="Update user",
    description="Update an existing user by PID",
    dependencies=[Depends(require("can_manage_users"))],
)
async def update_user(
    request: Request, pid: UUID, user_data: s.UserUpdate, db: AsyncSession = Depends(get_db)
):
    um = UserManager(db)
    updated_user = await um.update(pid=pid, data=user_data)
    return s.PromethiumResponse[s.User](data=updated_user)




@users_router.delete(
    "/api/v1/users/user",
    response_model=s.PromethiumResponse[bool],
    summary="Delete user",
    description="Delete a user by PID",
    dependencies=[Depends(require("can_manage_users"))],
)
async def delete_user(request: Request, pid: UUID, db: AsyncSession = Depends(get_db)):
    um = UserManager(db)
    ret = await um.delete(pid)
    return s.PromethiumResponse[bool](data=ret)
