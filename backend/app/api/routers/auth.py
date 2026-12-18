from fastapi import APIRouter, Depends, Response

from app.core.auth import get_current_user


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


@router.get("/me")
def get_me(
    response: Response,
    user: dict = Depends(get_current_user),
):
    roles = set(user["roles"])

    if "aim-pending" in roles:
        status = "pending"

    elif "aim-admin" in roles or "aim-user" in roles:
        status = "approved"

    else:
        status = "unassigned"

    response.headers["Cache-Control"] = "no-store"

    return {
        **user,
        "status": status,
    }
