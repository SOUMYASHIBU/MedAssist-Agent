"""Load local evidence documents (.md/.txt). Optional header block of `Key: value` lines
(Title, Source, URL, Label, Type) ends at the first blank line. Metadata is preserved, never invented."""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.core.exceptions import RetrievalError


@dataclass
class RawDocument:
    title: str
    source: str
    content: str
    url: Optional[str] = None
    label: Optional[str] = None
    doc_type: str = "general"


def parse_document(text: str, fallback_title: str) -> RawDocument:
    header: dict[str, str] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines) and ":" in lines[i] and lines[i].split(":", 1)[0].strip().lower() in {"title", "source", "url", "label", "type"}:
        k, v = lines[i].split(":", 1)
        header[k.strip().lower()] = v.strip()
        i += 1
    body = "\n".join(lines[i:]).strip()
    return RawDocument(
        title=header.get("title", fallback_title),
        source=header.get("source", "local file"),
        content=body,
        url=header.get("url") or None,
        label=header.get("label"),
        doc_type=header.get("type", "general"),
    )


def load_directory(directory: Path) -> list[RawDocument]:
    if not directory.is_dir():
        raise RetrievalError(f"Document directory not found: {directory}")
    docs = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() in {".md", ".txt"}:
            docs.append(parse_document(path.read_text(encoding="utf-8"), path.stem))
    return docs
