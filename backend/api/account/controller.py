from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.dependencies import get_db
from core.redis import get_redis
from core.security import verify_token
from extensions.smtp import SMTPMailer, get_mailer
from utils.custom_exception import (
    AuthenticationException,
    ConflictException,
    NotFoundException,
)
from utils.response import APIResponse, common_responses, make_error_examples, parse_responses

from .schema import PasswordChange, UserProfile, UserUpdate
from .services import change_password, get_user_by_id, update_user_profile

router = APIRouter(tags=["Account"])


def _to_user_profile(user) -> UserProfile:
    return UserProfile(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        pending_email=user.pending_email,
        phone=user.phone,
        status=user.status,
        created_at=user.created_at,
    )


@router.get(
    "/profile",
    response_model=APIResponse[UserProfile],
    summary="Get current user profile",
    responses=parse_responses(
        {200: ("User profile retrieved successfully", UserProfile)}, common_responses
    ),
)
async def get_user_profile_api(
    token: dict = Depends(verify_token), db: AsyncSession = Depends(get_db)
):
    """
    Get the current authenticated user's profile information.
    """
    try:
        user_id = token.get("sub")
        user = await get_user_by_id(db, user_id)

        if not user:
            raise NotFoundException("User not found")

        user_data = _to_user_profile(user)

        return APIResponse(code=200, message="User profile retrieved successfully", data=user_data)
    except NotFoundException:
        raise HTTPException(status_code=404, detail="User not found")
    except Exception:
        raise HTTPException(status_code=500)


@router.put(
    "/profile",
    response_model=APIResponse[UserProfile],
    response_model_exclude_unset=True,
    summary="Update current user profile",
    responses=parse_responses(
        {
            200: ("User profile updated successfully", UserProfile),
            202: ("Email verification required", UserProfile),
            404: ("User not found", None),
            409: ("Email already exists", None),
        },
        common_responses,
    ),
)
async def update_user_profile_api(
    user_update: UserUpdate,
    response: Response,
    token: dict = Depends(verify_token),
    db: AsyncSession = Depends(get_db),
    redis_client=Depends(get_redis),
    mailer: SMTPMailer = Depends(get_mailer),
):
    """
    Update the current authenticated user's profile information (excluding password).
    """
    try:
        user_id = token.get("sub")
        result = await update_user_profile(db, user_id, user_update, mailer, redis_client)

        if not result:
            raise NotFoundException("User not found")

        user, email_change_requested = result

        user_data = _to_user_profile(user)

        if email_change_requested:
            response.status_code = 202
            return APIResponse(code=202, message="Email verification required", data=user_data)

        return APIResponse(code=200, message="User profile updated successfully", data=user_data)
    except NotFoundException:
        raise HTTPException(status_code=404, detail="User not found")
    except ConflictException:
        raise HTTPException(status_code=409, detail="Email already exists")
    except Exception:
        raise HTTPException(status_code=500)


@router.put(
    "/password",
    response_model=APIResponse[None],
    response_model_exclude_unset=True,
    summary="Change current user password",
    responses=parse_responses(
        {
            200: ("Password changed successfully", None),
            404: ("User not found", None),
            401: (
                "Unauthorized",
                None,
                make_error_examples(
                    401,
                    {
                        "invalidToken": "Invalid or expired token",
                        "incorrectPassword": "Current password is incorrect",
                    },
                ),
            ),
        },
        common_responses,
    ),
)
async def change_user_password_api(
    password_change: PasswordChange,
    token: dict = Depends(verify_token),
    db: AsyncSession = Depends(get_db),
    redis_client=Depends(get_redis),
):
    """
    Change the current authenticated user's password.
    """
    try:
        user_id = token.get("sub")
        current_session_id = token.get("sid")
        success = await change_password(
            db,
            user_id,
            password_change,
            redis_client,
            current_session_id=current_session_id,
        )

        if not success:
            raise NotFoundException("User not found")

        return APIResponse(code=200, message="Password changed successfully")
    except AuthenticationException:
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    except NotFoundException:
        raise HTTPException(status_code=404, detail="User not found")
    except Exception:
        raise HTTPException(status_code=500)
