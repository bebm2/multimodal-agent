"""Tests for storage.image_store."""

import os
import tempfile
import uuid

import pytest

from storage.image_store import ImageStore


class TestImageStore:
    def test_ensure_root_creates_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = tmp / "images" if not isinstance(tmp, str) else f"{tmp}/images"
            store = ImageStore(root)
            path = store.ensure_root()
            assert path.exists()
            assert path.is_dir()

    def test_image_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            session_id = uuid.uuid4()
            image_id = uuid.uuid4()
            path = store.image_path(session_id, image_id, "png")
            assert path.parent == store.root / str(session_id)
            assert path.name == f"{image_id}.png"

    def test_image_path_without_dot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            session_id = uuid.uuid4()
            image_id = uuid.uuid4()
            path = store.image_path(session_id, image_id, ".png")
            assert path.name == f"{image_id}.png"

    def test_file_as_root_raises(self) -> None:
        # Use a file as root to trigger "not a directory" error.
        with tempfile.NamedTemporaryFile() as f:
            store = ImageStore(f.name)
            with pytest.raises(RuntimeError):
                store.ensure_root()

    def test_image_path_rejects_non_uuid_string(self) -> None:
        """Patch 3: image_path must reject strings that are not valid UUIDs (path traversal)."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            valid_uuid = uuid.uuid4()
            with pytest.raises(ValueError, match="must be a valid UUID"):
                store.image_path("../escape", valid_uuid, "png")
            with pytest.raises(ValueError, match="must be a valid UUID"):
                store.image_path(valid_uuid, "../escape", "png")

    def test_image_path_rejects_disallowed_extension(self) -> None:
        """Patch 3: image_path extension must be in whitelist."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            with pytest.raises(ValueError, match="image extension must be one of"):
                store.image_path(uuid.uuid4(), uuid.uuid4(), "exe")
            with pytest.raises(ValueError, match="image extension must be one of"):
                store.image_path(uuid.uuid4(), uuid.uuid4(), "../png")
            with pytest.raises(ValueError, match="image extension must be one of"):
                store.image_path(uuid.uuid4(), uuid.uuid4(), "")

    # --- Story 1.1 AC-7: ImageStore.save atomic write -------------------

    def test_save_writes_bytes(self) -> None:
        """E1.1: save writes bytes; file exists with same size."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            session_id = uuid.uuid4()
            image_id = uuid.uuid4()
            payload = b"\x89PNG\r\n\x1a\n" + b"fake-bytes" * 100
            path = store.save(session_id, image_id, "png", payload)
            assert path.exists()
            assert path.is_file()
            assert path.read_bytes() == payload
            assert path.name == f"{image_id}.png"
            assert path.parent == store.root / str(session_id)

    def test_save_uses_atomic_replace(self) -> None:
        """E1.2: after save, no .tmp file is left behind."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            session_id = uuid.uuid4()
            image_id = uuid.uuid4()
            path = store.save(session_id, image_id, "jpg", b"jpeg-bytes")
            tmp_candidates = list(path.parent.glob(f"{image_id}.*.tmp"))
            assert tmp_candidates == [], f"unexpected tmp files: {tmp_candidates}"

    def test_save_rejects_empty_data(self) -> None:
        """E1.3: empty bytes raise ValueError."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            with pytest.raises(ValueError, match="empty data"):
                store.save(uuid.uuid4(), uuid.uuid4(), "png", b"")

    def test_save_rejects_invalid_uuid(self) -> None:
        """E1.4: invalid session_id/image_id rejected by image_path()."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            valid_uuid = uuid.uuid4()
            with pytest.raises(ValueError, match="must be a valid UUID"):
                store.save("../escape", valid_uuid, "png", b"data")
            with pytest.raises(ValueError, match="must be a valid UUID"):
                store.save(valid_uuid, "../escape", "png", b"data")

    def test_save_rejects_unknown_extension(self) -> None:
        """E1.5: extension not in whitelist rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            store = ImageStore(tmp)
            with pytest.raises(ValueError, match="image extension must be one of"):
                store.save(uuid.uuid4(), uuid.uuid4(), "exe", b"data")
