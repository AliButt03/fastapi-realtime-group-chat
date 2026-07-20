from collections.abc import Mapping

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.security import hash_password, verify_password
from ..models.user import User
from ..repositories.user_repository import UserRepository
from ..schemas.auth import LoginRequest, RegisterRequest


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InactiveUserError(Exception):
    pass


class InvalidOIDCIdentityError(Exception):
    pass


class OIDCEmailConflictError(Exception):
    pass


class AuthService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = UserRepository(session)

    def register(self, request: RegisterRequest) -> User:
        email = str(request.email).strip().lower()
        if self.users.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError

        user = self.users.add_local_user(
            email=email,
            full_name=request.full_name,
            password_hash=hash_password(request.password),
        )
        try:
            # The service owns the transaction because registration includes
            # both the uniqueness rule and persistence as one business action.
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            constraint_name = getattr(
                getattr(error.orig, "diag", None),
                "constraint_name",
                None,
            )
            if constraint_name == "uq_users_email":
                raise EmailAlreadyRegisteredError from error
            raise

        self.session.refresh(user)
        return user

    def authenticate(self, request: LoginRequest) -> User:
        email = str(request.email).strip().lower()
        user = self.users.get_by_email(email)
        encoded_hash = user.password_hash if user is not None else None

        if not verify_password(request.password, encoded_hash):
            raise InvalidCredentialsError
        if user is None:
            raise InvalidCredentialsError
        if not user.is_active:
            raise InactiveUserError
        return user

    def authenticate_google(self, claims: Mapping[str, object]) -> User:
        provider_sub = claims.get("sub")
        raw_email = claims.get("email")
        email_verified = claims.get("email_verified")
        if (
            not isinstance(provider_sub, str)
            or not provider_sub
            or not isinstance(raw_email, str)
            or email_verified is not True
        ):
            raise InvalidOIDCIdentityError

        try:
            email = str(TypeAdapter(EmailStr).validate_python(raw_email)).lower()
        except ValidationError as error:
            raise InvalidOIDCIdentityError from error

        existing_identity = self.users.get_by_provider_identity(
            provider="google",
            provider_sub=provider_sub,
        )
        if existing_identity is not None:
            if not existing_identity.is_active:
                raise InactiveUserError
            return existing_identity

        # Matching an unlinked local email is deliberately a conflict. Email
        # ownership at Google is not permission to attach a second login method.
        if self.users.get_by_email(email) is not None:
            raise OIDCEmailConflictError

        raw_name = claims.get("name")
        full_name = (
            " ".join(raw_name.split())
            if isinstance(raw_name, str) and raw_name.strip()
            else email.split("@", maxsplit=1)[0]
        )[:200]
        user = self.users.add_oidc_user(
            email=email,
            full_name=full_name,
            provider="google",
            provider_sub=provider_sub,
        )
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            constraint_name = getattr(
                getattr(error.orig, "diag", None),
                "constraint_name",
                None,
            )
            if constraint_name == "uq_users_provider_sub":
                concurrent_user = self.users.get_by_provider_identity(
                    provider="google",
                    provider_sub=provider_sub,
                )
                if concurrent_user is not None and concurrent_user.is_active:
                    return concurrent_user
            if constraint_name == "uq_users_email":
                raise OIDCEmailConflictError from error
            raise

        self.session.refresh(user)
        return user
