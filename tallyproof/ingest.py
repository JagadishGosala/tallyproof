"""List the input files, hash them and mark exact duplicates (REQ-01–REQ-03)."""

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from tallyproof import config

log = logging.getLogger(__name__)

PDF_MESSAGE = "PDF files are not supported in this version"


@dataclass(frozen=True)
class Document:
    path: Path
    rel_path: str
    sha256: str
    duplicate_of: str | None = None  # rel_path of the first file with the same bytes
    error: str | None = None  # set when the file can only get a FAILED row


def list_documents(folder: Path) -> list[Document]:
    """Every image and PDF directly inside `folder`, in ascending order of name.

    Other files are skipped with one log line each. A missing folder raises NotADirectoryError.
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"input folder not found: {folder}")
    documents: list[Document] = []
    first_by_hash: dict[str, str] = {}
    for path in sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.name):
        extension = path.suffix.lower()
        if extension not in config.IMAGE_EXTENSIONS and extension != ".pdf":
            log.warning("skipped %s: not an image or PDF", path.name)
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        original = first_by_hash.setdefault(digest, path.name)
        documents.append(
            Document(
                path=path,
                rel_path=path.name,
                sha256=digest,
                duplicate_of=None if original == path.name else original,
                error=PDF_MESSAGE if extension == ".pdf" else None,
            )
        )
    return documents
