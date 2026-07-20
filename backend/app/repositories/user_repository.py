from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.user import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        statement = select(User).where(User.email == email)
        return self.session.scalar(statement)

    def get_by_provider_identity(
        self,
        *,
        provider: str,
        provider_sub: str,
    ) -> User | None:
        statement = select(User).where(
            User.provider == provider,
            User.provider_sub == provider_sub,
        )
        return self.session.scalar(statement)

    def add_local_user(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
    ) -> User:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=password_hash,
            provider="local",
            provider_sub=None,
        )
        self.session.add(user)
        self.session.flush()
        return user

    def add_oidc_user(
        self,
        *,
        email: str,
        full_name: str,
        provider: str,
        provider_sub: str,
    ) -> User:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=None,
            provider=provider,
            provider_sub=provider_sub,
        )
        self.session.add(user)
        self.session.flush()
        return user
