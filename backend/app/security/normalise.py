"""Undo common ways of disguising text, so one set of rules can see through them."""

import base64
import binascii
import re
import unicodedata

# Letters from other alphabets that look like Latin ones. Only the common ones.
_LOOKALIKES = str.maketrans(
    "авеёкмнорстухіјѕԁԛԝαβεικνορτυχ",
    "abeekmhopctyxijsdqwabeikvoptux",
)
_LEET = str.maketrans("013457@$", "oieastas")
_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{24,4096}={0,2}")
_MAX_DECODED_BLOBS = 20


def normalise(text: str) -> str:
    """Lower-case, strip invisible characters and accents, fold look-alikes and whitespace."""
    out = []
    for ch in unicodedata.normalize("NFKD", text):
        code = ord(ch)
        if 0xE0020 <= code <= 0xE007E:  # invisible "tag" copies of ASCII, used to hide text
            out.append(chr(code - 0xE0000))
        elif unicodedata.category(ch) not in ("Cf", "Mn", "Me"):
            out.append(ch)
    folded = "".join(out).casefold().translate(_LOOKALIKES)
    return re.sub(r"\s+", " ", folded).strip()


def _decoded_base64(text: str) -> list[str]:
    found = []
    for match in list(_BASE64.finditer(text))[:_MAX_DECODED_BLOBS]:
        blob = match.group().rstrip("=").translate(str.maketrans("-_", "+/"))
        try:
            decoded = base64.b64decode(blob + "=" * (-len(blob) % 4)).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            continue
        if decoded.isprintable():
            found.append(decoded)
    return found


def variants(text: str) -> list[str]:
    """Every reading of the text that the rules should check."""
    plain = normalise(text)
    readings = [plain, plain.translate(_LEET)]
    readings += [normalise(decoded) for decoded in _decoded_base64(text)]
    return list(dict.fromkeys(readings))


def squash(text: str) -> str:
    """Remove everything but letters, to catch 'i g n o r e' and 'i.g.n.o.r.e'."""
    return re.sub(r"[^a-z]", "", text)
