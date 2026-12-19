from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import clear_session_cookie, current_user, set_session_cookie
from ..database.engine import get_db
from ..managers import UserManager
from ..security import create_access_token
from .. import schemas as s

auth_router = APIRouter(tags=["Auth"])


@auth_router.post(
    "/api/v1/auth/login",
    response_model=s.PromethiumResponse[s.User],
    summary="Log in",
    description="Verify an email and password and set the HttpOnly session cookie",
)
async def login(
    request: Request, response: Response, login_data: s.LoginRequest, db: AsyncSession = Depends(get_db)
):
    um = UserManager(db)
    user = await um.authenticate(login_data.email, login_data.password)
    set_session_cookie(response, create_access_token(user.pid))
    return s.PromethiumResponse[s.User](data=user)


@auth_router.post(
    "/api/v1/auth/logout",
    response_model=s.PromethiumResponse[bool],
    summary="Log out",
    description="Clear the session cookie",
)
async def logout(request: Request, response: Response):
    clear_session_cookie(response)
    return s.PromethiumResponse[bool](data=True)


@auth_router.get(
    "/api/v1/auth/me",
    response_model=s.PromethiumResponse[s.User],
    summary="Current user",
    description="Return the signed-in user",
)
async def me(request: Request, user: s.User = Depends(current_user)):
    return s.PromethiumResponse[s.User](data=user)


@auth_router.post(
    "/api/v1/auth/change_password",
    response_model=s.PromethiumResponse[bool],
    summary="Change password",
    description="Change the signed-in user's password after checking the current one",
)
async def change_password(
    request: Request,
    body: s.ChangePasswordRequest,
    user: s.User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    um = UserManager(db)
    ret = await um.change_password(user.pid, body.current_password, body.new_password)
    return s.PromethiumResponse[bool](data=ret)
