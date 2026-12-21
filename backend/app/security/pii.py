"""Mask personal data before text leaves SupportIQ for an AI provider."""

import re

_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_PHONE = re.compile(
    r"(?<![\w-])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)|\d{2,4})(?:[ .-]?\d{3,4}){2}(?![\w-])"
)


def _is_card(digits: str) -> bool:
    """Luhn checksum, so long order or tracking numbers are not mistaken for cards."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def mask_pii(text: str) -> str:
    text = _EMAIL.sub("[EMAIL]", text)
    text = _CARD.sub(
        lambda m: "[CARD]" if _is_card(re.sub(r"\D", "", m.group())) else m.group(), text
    )
    return _PHONE.sub("[PHONE]", text)
