def chunk_text(text: str, max_chars: int = 700) -> list[str]:
    """Paragraph-aware chunking: pack paragraphs up to max_chars; split oversized paragraphs by sentence/words."""
    chunks: list[str] = []
    current = ""
    for para in (p.strip() for p in text.split("\n\n") if p.strip()):
        pieces = [para] if len(para) <= max_chars else _split_long(para, max_chars)
        for piece in pieces:
            if current and len(current) + len(piece) + 2 > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def _split_long(text: str, max_chars: int) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        if cur and len(cur) + len(word) + 1 > max_chars:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        out.append(cur)
    return out
