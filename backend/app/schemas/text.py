from typing import Annotated

from pydantic import AfterValidator


def _storable(value: str) -> str:
    """PostgreSQL text cannot hold NUL or lone surrogates; refuse them as invalid input."""
    if "\x00" in value or any("\ud800" <= ch <= "\udfff" for ch in value):
        raise ValueError("contains characters that cannot be stored")
    return value


StorableText = Annotated[str, AfterValidator(_storable)]
