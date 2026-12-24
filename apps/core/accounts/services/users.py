"""User service.

System-level operations under `UserService.Global` (no account context
needed, User isn't account-scoped; users join accounts via UserProfile).
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.hashers import check_password

from accounts.constants import AccountsSignup
from accounts.models.user import User


class UserGlobal:
    @staticmethod
    def create(*, email: str, password: str) -> User:
        """Create an active user. Raises if email already exists (uniqueness
        is enforced at the DB level; callers should pre-check via
        `email_exists` if they want a clean validation error)."""
        return User.objects.create_user(email=email, password=password)

    @staticmethod
    def any_exist() -> bool:
        """Whether this server has any user yet (a self-hosted install's first
        sign-up makes its owner)."""
        return User.objects.exists()

    @staticmethod
    def signup_open(*, users_exist: bool | None = None) -> bool:
        """Whether this server takes a new account now: always when sign-up is
        open, else (FIRST) only while it has none, so its first visitor becomes
        its owner. Sign-up refuses otherwise, and `/v1/instance` says so.
        `users_exist`: an `any_exist()` the caller already read (asked only
        when it matters, otherwise)."""
        if settings.ACCOUNTS_SIGNUP == AccountsSignup.OPEN:
            return True
        return not (UserGlobal.any_exist() if users_exist is None else users_exist)

    @staticmethod
    def email_exists(email: str) -> bool:
        # iexact: pair with the Lower(email) unique constraint so case
        # differences don't slip through ("Alice@x.com" matches an
        # existing "alice@x.com").
        return User.objects.filter(email__iexact=email).exists()

    @staticmethod
    def get_by_email(email: str) -> User:
        """Raises User.DoesNotExist if missing. Case-insensitive."""
        return User.objects.get(email__iexact=email)

    @staticmethod
    def find_by_email(email: str) -> User | None:
        """The user with this email, any case, or None."""
        return User.objects.filter(email__iexact=email).first()

    @staticmethod
    def password_matches(user: User, raw_password: str) -> bool:
        """Whether `raw_password` is the user's password, writing nothing
        (`User.check_password` saves a re-hash when the stored one is from
        an older hasher)."""
        return check_password(raw_password, user.password)

    @staticmethod
    def get(id: str) -> User:
        """Raises User.DoesNotExist if missing."""
        return User.objects.get(id=id)


class UserService:
    """Account-scoped service for user reads/writes. Currently a stub,
    no scoped operations defined yet; add as scoped needs appear.
    """

    Global = UserGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("UserService requires account_id")
        self.account_id = account_id
