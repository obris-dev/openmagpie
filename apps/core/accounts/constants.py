"""Constants for the accounts app."""

from enum import StrEnum


class AccountsSignup(StrEnum):
    """Who can create an account here (`ACCOUNTS_SIGNUP`).

    - OPEN: anyone who reaches sign-up.
    - FIRST: only the first person, on a server with no account yet: its
      owner signs up, and sign-up closes behind them (an opt-in for a
      single-owner install reachable by people who shouldn't have an
      account). OPEN reopens it.
    """

    OPEN = "open"
    FIRST = "first"


PROFILE_STATUS_PENDING = "pending"
PROFILE_STATUS_ACCEPTED = "accepted"
PROFILE_STATUS_ACTIVE = "active"
PROFILE_STATUS_REVOKED = "revoked"

PROFILE_STATUS_CHOICES = [
    (PROFILE_STATUS_PENDING, "Pending"),
    (PROFILE_STATUS_ACCEPTED, "Accepted"),
    (PROFILE_STATUS_ACTIVE, "Active"),
    (PROFILE_STATUS_REVOKED, "Revoked"),
]

PROFILE_ROLE_OWNER = "owner"
PROFILE_ROLE_USER = "user"

PROFILE_ROLE_CHOICES = [
    (PROFILE_ROLE_OWNER, "Owner"),
    (PROFILE_ROLE_USER, "User"),
]
