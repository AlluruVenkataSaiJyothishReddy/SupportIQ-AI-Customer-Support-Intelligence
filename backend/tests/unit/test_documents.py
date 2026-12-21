import pytest

from app.ai.documents import MAX_TEXT, PASSAGE_CHARS, UnreadableDocument, read_pages, split


def pdf(*pages: str) -> bytes:
    """A small valid PDF with one line of text on each page."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET" if text else ""
        kids.append(f"{len(objects) + 1} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objects) + 2} 0 R"
            " /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
            " >> >> >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    table = "".join(f"{o:010} 00000 n \n" for o in offsets)
    size = len(objects) + 1
    return (
        out
        + (
            f"xref\n0 {size}\n0000000000 65535 f \n{table}"
            f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF"
        ).encode()
    )


def markdown(text: str):
    return split(read_pages(text.encode(), "text/markdown"))


def test_passages_keep_their_heading():
    found = markdown("# Shop\nHello.\n## Refunds\nWithin 30 days.\n\nUnused only.\n## Post\nFast.")
    assert [(p.heading, p.content) for p in found] == [
        ("Shop", "Hello."),
        ("Refunds", "Within 30 days.\n\nUnused only."),
        ("Post", "Fast."),
    ]


def test_long_text_is_split_without_losing_anything():
    words = [f"word{i}" for i in range(2000)]
    found = markdown(" ".join(words[:1000]) + ". " + " ".join(words[1000:]))
    assert len(found) > 10 and all(len(p.content) <= PASSAGE_CHARS for p in found)
    assert " ".join(p.content for p in found).replace(".", "").split() == words
    assert "".join(p.content for p in markdown("x" * 3000)) == "x" * 3000


def test_pdf_passages_know_their_page():
    pages = read_pages(pdf("Refunds take five days", "Express costs twelve"), "application/pdf")
    assert [(p.page, p.content) for p in split(pages)] == [
        (1, "Refunds take five days"),
        (2, "Express costs twelve"),
    ]


@pytest.mark.parametrize(
    ("data", "kind", "message"),
    [
        (b"%PDF-1.4 rubbish", "application/pdf", "damaged"),
        (pdf(""), "application/pdf", "No text"),
        (b"\xff\xfe\x00", "text/plain", "UTF-8"),
        (b"  \n ", "text/plain", "No text"),
        (b"a " * MAX_TEXT, "text/plain", "too much text"),
    ],
)
def test_unreadable_files_are_explained(data, kind, message):
    with pytest.raises(UnreadableDocument, match=message):
        split(read_pages(data, kind))
