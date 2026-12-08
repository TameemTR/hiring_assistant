from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.modules.auth.dependencies import (
    CurrentUser,
    get_auth_service,
    require_registration_access,
)
from app.modules.auth.schemas import RegisterRequest, TokenResponse, UserResponse
from app.modules.auth.services import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_registration_access)],
)
async def register(data: RegisterRequest, service: AuthServiceDep):
    return await service.register(data)


@router.post("/login", response_model=TokenResponse)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: AuthServiceDep,
):
    # OAuth2 forms call the email field "username".
    return await service.login(form.username, form.password)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser):
    return user
