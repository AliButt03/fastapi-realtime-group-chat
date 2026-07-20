from typing import Annotated
from urllib.parse import quote

from authlib.integrations.base_client.errors import OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from ...core.config import Settings, get_settings
from ...core.oidc import GoogleOIDCClient, OIDCClaimsError
from ...core.security import create_access_token
from ...db.session import get_db
from ...services.auth_service import (
    AuthService,
    InactiveUserError,
    InvalidOIDCIdentityError,
    OIDCEmailConflictError,
)


router = APIRouter(prefix="/auth/google", tags=["authentication"])


def get_google_oidc_client(
    settings: Settings = Depends(get_settings),
) -> GoogleOIDCClient:
    return GoogleOIDCClient(settings)


GoogleClient = Annotated[GoogleOIDCClient, Depends(get_google_oidc_client)]


@router.get("/login")
async def google_login(
    request: Request,
    client: GoogleClient,
) -> RedirectResponse:
    return await client.authorize_redirect(request)


@router.get("/callback")
async def google_callback(
    request: Request,
    client: GoogleClient,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    try:
        claims = await client.fetch_verified_claims(request)
        user = AuthService(session).authenticate_google(claims)
    except (OAuthError, OIDCClaimsError, InvalidOIDCIdentityError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google authentication could not be verified",
        ) from error
    except OIDCEmailConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This email already has an account; sign in with its existing method"
            ),
        ) from error
    except InactiveUserError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        ) from error

    access_token = create_access_token(user.id, settings)
    frontend_url = str(settings.frontend_base_url).rstrip("/")
    # The token is placed in the URL fragment, which browsers do not send to
    # web servers. The frontend stores it in sessionStorage and removes it from
    # the address bar immediately after the OAuth handoff.
    return RedirectResponse(
        url=f"{frontend_url}/#access_token={quote(access_token, safe='')}",
        status_code=status.HTTP_302_FOUND,
    )
