"""Text a request carries into a stored or queried value.

Postgres can't hold a NUL character in a text column or a query, so a string
carrying one is refused at the boundary (a 400 under its field), in the words
DRF's `CharField` uses, so a Pydantic-validated body and a DRF one say the same.
"""

from typing import Annotated

from pydantic import AfterValidator

# An id this server makes (a ULID): its length, the most an id field takes.
ID_MAX = 26

NUL = "\x00"
NUL_REFUSED = "Null characters are not allowed."


def refuse_nul(value: str) -> str:
    if NUL in value:
        raise ValueError(NUL_REFUSED)
    return value


# A string that may be stored or queried: no NUL.
StoredStr = Annotated[str, AfterValidator(refuse_nul)]

__all__ = ["ID_MAX", "NUL", "NUL_REFUSED", "StoredStr", "refuse_nul"]
