from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError, PermissionDeniedError
from app.core.security import decode_token
from app.models.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError as exc:
        raise AppError("登录状态已失效，请重新登录", "UNAUTHORIZED", 401) from exc
    user = db.scalar(select(User).where(User.id == payload.get("sub"), User.status == "active"))
    if not user:
        raise AppError("账号不存在或已停用", "UNAUTHORIZED", 401)
    return user


def require_roles(*roles: str) -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role.code not in roles:
            raise PermissionDeniedError()
        return user

    return dependency

