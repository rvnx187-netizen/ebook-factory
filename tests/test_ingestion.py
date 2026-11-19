import hashlib
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from app.ingestion.source_manager import import_directory, sha256_file
from app.models import ExtractedContent, Source
from app.security import is_within_directory, safe_output_name, validate_directory


def test_sha256_and_recursive_inventory_with_duplicates(tmp_path: Path, client):
    root = tmp_path / "library"
    (root / "nested").mkdir(parents=True)
    content = b"Conteudo ficticio do teste."
    (root / "first.txt").write_bytes(content)
    (root / "nested" / "copy.txt").write_bytes(content)
    (root / "nested" / "ignored.bin").write_bytes(b"unsupported")
    (root / ".git").mkdir()
    (root / ".git" / "private.txt").write_text("ignored", encoding="utf-8")

    assert sha256_file(root / "first.txt") == hashlib.sha256(content).hexdigest()
    response = client.post("/api/import", json={"directory": str(root)})
    assert response.status_code == 202
    job_id = response.json()["id"]
    import time
    for _ in range(100):
        state = client.get("/api/jobs").json()
        job = next(item for item in state if item["id"] == job_id)
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.03)
    assert job["status"] == "completed", job
    sources = client.get("/api/sources").json()
    assert len(sources) == 2
    assert all(item["sha256"] == hashlib.sha256(content).hexdigest() for item in sources)
    assert sum(item["duplicate_of_id"] is not None for item in sources) == 1
    assert all(item["process_status"] == "completed" for item in sources)


def test_empty_and_corrupt_files_are_explicitly_recorded(tmp_path: Path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models import Base

    root = tmp_path / "library"
    root.mkdir()
    (root / "empty.txt").write_bytes(b"")
    (root / "damaged.pdf").write_bytes(b"not-pdf")
    engine = create_engine(f"sqlite:///{(tmp_path / 'sources.db').as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session() as session:
        summary = import_directory(session, root)
        sources = {source.name: source for source in session.scalars(select(Source))}
        assert summary["empty"] == 1
        assert summary["failed"] == 1
        assert sources["empty.txt"].process_status == "empty"
        assert sources["damaged.pdf"].process_status == "failed"
        assert sources["damaged.pdf"].error_message
        empty_text = session.scalar(select(ExtractedContent).where(
            ExtractedContent.source_id == sources["empty.txt"].id
        ))
        assert empty_text.extraction_status == "empty"
    engine.dispose()


def test_unmodified_files_are_not_reprocessed(tmp_path: Path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models import Base

    root = tmp_path / "library"
    root.mkdir()
    (root / "note.txt").write_text("first text", encoding="utf-8")
    engine = create_engine(f"sqlite:///{(tmp_path / 'skip.db').as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session() as session:
        first = import_directory(session, root)
        second = import_directory(session, root)
        assert first["extracted"] == 1
        assert second["skipped"] == 1
        assert session.scalar(select(Source).where(Source.name == "note.txt")).process_status == "completed"
    engine.dispose()


def test_reprocess_and_large_file_status(tmp_path: Path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.ingestion.source_manager as source_manager
    from app.models import Base

    root = tmp_path / "library"
    root.mkdir()
    note = root / "note.txt"
    note.write_text("before", encoding="utf-8")
    engine = create_engine(f"sqlite:///{(tmp_path / 'reprocess.db').as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session() as session:
        import_directory(session, root)
        original_stat = note.stat()
        note.write_text("after!", encoding="utf-8")
        os.utime(note, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        changed = import_directory(session, root)
        assert changed["extracted"] == 1
        assert changed["failed"] == 0
        source = session.scalar(select(Source).where(Source.name == "note.txt"))
        content = session.scalar(select(ExtractedContent).where(ExtractedContent.source_id == source.id))
        assert content.text == "after!"

        note.write_text("updated source text", encoding="utf-8")
        summary = import_directory(session, root, reprocess=True)
        assert summary["extracted"] == 1
        assert summary["failed"] == 0
        source = session.scalar(select(Source).where(Source.name == "note.txt"))
        content = session.scalar(select(ExtractedContent).where(ExtractedContent.source_id == source.id))
        assert content.text == "updated source text"

        monkeypatch.setattr(source_manager, "MAX_FILE_BYTES", 3)
        large_summary = import_directory(session, root, reprocess=True)
        assert large_summary["too_large"] == 1
        assert large_summary["failed"] == 0
        assert source.process_status == "too_large"
        assert content.extraction_status == "too_large"
    engine.dispose()


def test_path_protection_and_safe_names(tmp_path: Path):
    root = tmp_path / "root"
    outside = tmp_path / "outside.txt"
    root.mkdir()
    outside.write_text("fixture", encoding="utf-8")
    assert not is_within_directory(outside, root)
    assert validate_directory(root) == root.resolve()
    assert safe_output_name("../../ebook: name") == "ebook-name"
    with pytest.raises(ValueError):
        safe_output_name("..")


def test_directory_symlink_is_rejected_when_supported(tmp_path: Path):
    real = tmp_path / "real"
    link = tmp_path / "link"
    real.mkdir()
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Criação de link simbólico indisponível neste ambiente.")
    with pytest.raises(Exception):
        validate_directory(link)
