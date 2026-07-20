from collections.abc import Mapping

from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request
from starlette.responses import RedirectResponse

from .config import Settings


class OIDCClaimsError(Exception):
    pass


class GoogleOIDCClient:
    def __init__(self, settings: Settings) -> None:
        oauth = OAuth()
        client = oauth.register(
            name="google",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            server_metadata_url=(
                "https://accounts.google.com/.well-known/openid-configuration"
            ),
            client_kwargs={"scope": "openid email profile"},
        )
        if client is None:
            raise RuntimeError("Google OIDC client registration failed")
        self.client = client
        self.redirect_uri = settings.google_redirect_uri

    async def authorize_redirect(self, request: Request) -> RedirectResponse:
        return await self.client.authorize_redirect(request, self.redirect_uri)

    async def fetch_verified_claims(
        self,
        request: Request,
    ) -> Mapping[str, object]:
        # Authlib validates state, exchanges the authorization code, and uses
        # Google's discovery metadata/JWKS to validate the OIDC ID token.
        token = await self.client.authorize_access_token(request)
        claims = token.get("userinfo")
        if not isinstance(claims, Mapping):
            raise OIDCClaimsError("Google did not return verified user claims")
        return claims
