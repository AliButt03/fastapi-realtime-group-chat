from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from ..core.config import Settings, get_settings
from ..core.security import decode_access_token
from ..db.session import get_db
from ..models.user import User
from ..repositories.user_repository import UserRepository


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def authentication_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    return resolve_current_user(token, session, settings)


def resolve_current_user(
    token: str,
    session: Session,
    settings: Settings,
) -> User:
    """Resolve a JWT to an active user for HTTP or WebSocket transports."""

    try:
        payload = decode_access_token(token, settings)
        subject = payload.get("sub")
        user_id = int(subject) if isinstance(subject, str) else None
    except (InvalidTokenError, TypeError, ValueError) as error:
        raise authentication_error() from error

    if user_id is None:
        raise authentication_error()

    # A valid token proves how it was issued; resolving the user again proves
    # the account still exists and remains active for this request.
    user = UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise authentication_error()
    return user
