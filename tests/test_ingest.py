"""Listing input files, hashing and duplicates (REQ-01–REQ-03). Gate: AC-01, AC-02 (ingest level)."""

import hashlib
import logging

import pytest

from builders import ingest_folder, save_image
from tallyproof import config
from tallyproof.ingest import list_documents


def by_name(folder):
    return {doc.rel_path: doc for doc in list_documents(folder)}


def test_files_in_order_and_others_skipped(tmp_path, caplog):
    """AC-01: images and PDF listed in ascending order; notes.txt gives one log line and no entry."""
    folder = ingest_folder(tmp_path)
    with caplog.at_level(logging.INFO, logger="tallyproof"):
        documents = list_documents(folder)
    assert [d.rel_path for d in documents] == [
        "a.png", "b.png", "c.png", "corrupt.png", "dup_of_a.png", "scan.pdf",
    ]
    assert [d.path for d in documents] == [folder / d.rel_path for d in documents]
    assert len(caplog.records) == 1 and "notes.txt" in caplog.records[0].getMessage()


def test_pdf_is_listed_with_its_failure(tmp_path):
    """AC-01: the PDF gets a row that will be FAILED."""
    documents = by_name(ingest_folder(tmp_path))
    assert documents["scan.pdf"].error == "PDF files are not supported in this version"
    assert [name for name, d in documents.items() if d.error] == ["scan.pdf"]


def test_sha256_and_duplicates(tmp_path):
    """AC-02: sha256 of the file bytes; the later copy points at the first one."""
    folder = ingest_folder(tmp_path)
    documents = by_name(folder)
    for name, document in documents.items():
        assert document.sha256 == hashlib.sha256((folder / name).read_bytes()).hexdigest()
    assert documents["dup_of_a.png"].duplicate_of == "a.png"
    assert documents["dup_of_a.png"].sha256 == documents["a.png"].sha256
    assert [name for name, d in documents.items() if d.duplicate_of] == ["dup_of_a.png"]


def test_third_copy_points_at_the_first(tmp_path):
    folder = ingest_folder(tmp_path)
    (folder / "z.png").write_bytes((folder / "a.png").read_bytes())
    assert by_name(folder)["z.png"].duplicate_of == "a.png"


def test_extensions_any_case_and_no_recursion(tmp_path):
    """REQ-01: every IMAGE_EXTENSIONS entry, lower-cased; sub-folders are not read."""
    names = [f"f{i}{ext.upper()}" for i, ext in enumerate(sorted(config.IMAGE_EXTENSIONS))] + ["x.PDF"]
    for name in names:
        (tmp_path / name).write_bytes(name.encode())
    (tmp_path / "sub").mkdir()
    save_image(tmp_path / "sub", "inner.png", "blank")
    assert [d.rel_path for d in list_documents(tmp_path)] == sorted(names)


def test_missing_folder_raises(tmp_path):
    """REQ-41: a fatal error for the caller."""
    with pytest.raises(NotADirectoryError):
        list_documents(tmp_path / "absent")
