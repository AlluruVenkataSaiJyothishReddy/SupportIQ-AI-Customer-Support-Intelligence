"""Turn an uploaded file into passages that are small enough to search and quote."""

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

MAX_PAGES = 300
MAX_TEXT = 1_000_000
# The embedding model reads about 1,000 characters and ignores the rest.
PASSAGE_CHARS = 800
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$")


class UnreadableDocument(Exception):
    """The message is shown to the person who uploaded it."""


@dataclass(frozen=True)
class Passage:
    content: str
    heading: str | None = None
    page: int | None = None


def read_pages(data: bytes, content_type: str) -> list[tuple[int | None, str]]:
    if content_type == "application/pdf":
        return _pdf_pages(data)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnreadableDocument("The file is not UTF-8 text") from exc
    return [(None, text)]


def _pdf_pages(data: bytes) -> list[tuple[int | None, str]]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UnreadableDocument("The PDF is password-protected")
        if len(reader.pages) > MAX_PAGES:
            raise UnreadableDocument(f"The PDF has more than {MAX_PAGES} pages")
        return [(i, page.extract_text()) for i, page in enumerate(reader.pages, start=1)]
    except UnreadableDocument:
        raise
    except Exception as exc:  # a damaged file can fail in many ways inside the parser
        raise UnreadableDocument("The PDF is damaged or cannot be read") from exc


def split(pages: list[tuple[int | None, str]]) -> list[Passage]:
    if sum(len(text) for _, text in pages) > MAX_TEXT:
        raise UnreadableDocument("The document has too much text. Split it into smaller files.")
    passages: list[Passage] = []
    heading = None
    for page, text in pages:
        text = "".join(c for c in text if c != "\x00" and not "\ud800" <= c <= "\udfff")
        waiting: list[str] = []

        def flush(heading, page=page, waiting=waiting):
            if waiting:
                passages.append(Passage("\n\n".join(waiting), heading, page))
                waiting.clear()

        for paragraph in _paragraphs(text):
            title = _HEADING.match(paragraph)
            if title:
                flush(heading)
                heading = title.group(1)[:500]
                continue
            for piece in _pieces(paragraph):
                if waiting and sum(map(len, waiting)) + len(piece) > PASSAGE_CHARS:
                    flush(heading)
                waiting.append(piece)
        flush(heading)
    if not passages:
        raise UnreadableDocument("No text was found. A scanned document needs text recognition.")
    return passages


def _paragraphs(text: str) -> list[str]:
    found: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        lines: list[str] = []
        for line in block.strip().splitlines():
            if _HEADING.match(line.strip()):
                found.append("\n".join(lines))
                lines = []
                found.append(line.strip())
            else:
                lines.append(line.rstrip())
        found.append("\n".join(lines))
    return [p for p in found if p.strip()]


def _pieces(paragraph: str) -> list[str]:
    """Split a long paragraph between sentences, or between words if a sentence is too long."""
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        while len(sentence) > PASSAGE_CHARS:
            cut = sentence.rfind(" ", 1, PASSAGE_CHARS)
            cut = cut if cut > 0 else PASSAGE_CHARS
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if current and len(current) + len(sentence) >= PASSAGE_CHARS:
            pieces.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    return [*pieces, current] if current else pieces
