"""Tests for POST /sessions/{session_id}/upload-image (Story 1.1 AC-1/2/3/5)."""

from __future__ import annotations

import io
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def upload_client(tmp_path: Path):
    """TestClient with IMAGE_STORAGE_ROOT patched to a temp dir, plus isolated repo."""
    from memory.session_repository import _reset_in_memory_session_repository

    _reset_in_memory_session_repository()
    from service import app
    from service import service as service_module

    with patch.object(service_module.settings, "IMAGE_STORAGE_ROOT", str(tmp_path)):
        with TestClient(app) as client:
            yield client, tmp_path
    _reset_in_memory_session_repository()


def _png_bytes(payload: bytes = b"fake-png-bytes") -> bytes:
    """伪造 PNG 字节（不含真实 PNG 头部，本 Story 不做图像解码）。"""
    return payload


class TestUploadHappyPath:
    """E3.1-E3.2: 成功路径。"""

    def test_upload_happy_path(self, upload_client) -> None:
        """E3.1: JPG + text 同时上传 → 200 + 返回字段正确。"""
        client, _ = upload_client
        session_id = uuid.uuid4()
        response = client.post(
            f"/sessions/{session_id}/upload-image",
            files={"file": ("invoice.jpg", io.BytesIO(b"\xff\xd8\xff" + b"x" * 100), "image/jpeg")},
            data={"text": "提取这张发票的报销信息"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["session_id"] == str(session_id)
        assert uuid.UUID(body["image_id"])  # parses as UUID
        assert body["storage_path"].endswith(".jpg")
        assert body["mime_type"] == "image/jpeg"
        assert str(session_id) in body["storage_path"]

    def test_upload_image_only(self, upload_client) -> None:
        """E3.2: 仅图片 → 写入 1 条 UserImageContent。"""
        client, _ = upload_client
        from memory.session_repository import get_in_memory_session_repository

        session_id = uuid.uuid4()
        response = client.post(
            f"/sessions/{session_id}/upload-image",
            files={"file": ("photo.png", io.BytesIO(_png_bytes()), "image/png")},
        )
        assert response.status_code == 200, response.text
        repo = get_in_memory_session_repository()
        import asyncio

        messages = asyncio.run(
            repo.load_messages(
                _make_ctx_sync(session_id, response.json()["image_id"])
            )
        )
        # 1 条 UserImageContent，0 条 UserTextContent
        from schema.messages import UserImageContent, UserTextContent

        assert len(messages) == 1
        assert isinstance(messages[0], UserImageContent)
        assert not any(isinstance(m, UserTextContent) for m in messages)


class TestUploadText:
    """E3.3: 文本拆分行为（AD-11）。"""

    def test_upload_text_only_whitespace_skips_text_message(self, upload_client) -> None:
        """E3.3: text 纯空白 → 不写入 UserTextContent。"""
        client, _ = upload_client
        from memory.session_repository import get_in_memory_session_repository

        session_id = uuid.uuid4()
        response = client.post(
            f"/sessions/{session_id}/upload-image",
            files={"file": ("a.png", io.BytesIO(_png_bytes()), "image/png")},
            data={"text": "   \t\n  "},
        )
        assert response.status_code == 200
        repo = get_in_memory_session_repository()
        import asyncio

        messages = asyncio.run(
            repo.load_messages(
                _make_ctx_sync(session_id, response.json()["image_id"])
            )
        )
        from schema.messages import UserTextContent

        assert not any(isinstance(m, UserTextContent) for m in messages)

    def test_upload_text_and_image_splits_into_two_messages(self, upload_client) -> None:
        """split_user_turn 顺序：先 UserImageContent，后 UserTextContent。"""
        client, _ = upload_client
        from memory.session_repository import get_in_memory_session_repository

        session_id = uuid.uuid4()
        response = client.post(
            f"/sessions/{session_id}/upload-image",
            files={"file": ("a.png", io.BytesIO(_png_bytes()), "image/png")},
            data={"text": "帮我提取关键字"},
        )
        assert response.status_code == 200
        repo = get_in_memory_session_repository()
        import asyncio

        messages = asyncio.run(
            repo.load_messages(
                _make_ctx_sync(session_id, response.json()["image_id"])
            )
        )
        from schema.messages import UserImageContent, UserTextContent

        assert len(messages) == 2
        assert isinstance(messages[0], UserImageContent)
        assert isinstance(messages[1], UserTextContent)
        assert messages[1].text == "帮我提取关键字"


class TestUploadValidation:
    """E3.4-E3.6: 校验失败。"""

    def test_rejects_invalid_extension(self, upload_client) -> None:
        """E3.4: .exe → 400 + INVALID_IMAGE_FORMAT。"""
        client, _ = upload_client
        response = client.post(
            f"/sessions/{uuid.uuid4()}/upload-image",
            files={"file": ("malware.exe", io.BytesIO(b"x" * 10), "application/octet-stream")},
        )
        assert response.status_code == 400
        body = response.json()
        assert body["error_code"] == "INVALID_IMAGE_FORMAT"
        assert "extension" in body["detail"]

    def test_rejects_mime_mismatch(self, upload_client) -> None:
        """E3.5: 声明 .png 但 Content-Type=image/svg+xml → 400 + MIME_MISMATCH。"""
        client, _ = upload_client
        response = client.post(
            f"/sessions/{uuid.uuid4()}/upload-image",
            files={"file": ("evil.png", io.BytesIO(b"x" * 10), "image/svg+xml")},
        )
        assert response.status_code == 400
        body = response.json()
        assert body["error_code"] == "MIME_MISMATCH"
        assert body["detail"]["extension"] == "png"
        assert body["detail"]["content_type"] == "image/svg+xml"

    def test_rejects_oversized(self, upload_client) -> None:
        """E3.6: > 10 MB → 400 + IMAGE_TOO_LARGE。"""
        client, _ = upload_client
        # 11 MB
        big = b"\x89PNG\r\n\x1a\n" + b"x" * (11 * 1024 * 1024)
        response = client.post(
            f"/sessions/{uuid.uuid4()}/upload-image",
            files={"file": ("big.png", io.BytesIO(big), "image/png")},
        )
        assert response.status_code == 400
        body = response.json()
        assert body["error_code"] == "IMAGE_TOO_LARGE"
        assert body["detail"]["size_bytes"] == len(big)

    def test_rejects_no_side_effects_on_validation_failure(self, upload_client) -> None:
        """AC-3: 校验失败时不写盘、不创建会话、不生成 image_id。"""
        client, tmp = upload_client
        from memory.session_repository import get_in_memory_session_repository

        sid = uuid.uuid4()
        response = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("bad.exe", io.BytesIO(b"x" * 10), "application/octet-stream")},
        )
        assert response.status_code == 400
        # 无文件写入
        assert list(tmp.rglob("*")) == [tmp] or all(
            p == tmp for p in tmp.rglob("*")
        ), f"unexpected files in tmp: {list(tmp.rglob('*'))}"
        # 仓储无 session
        repo = get_in_memory_session_repository()
        import asyncio

        msgs = asyncio.run(repo.load_messages(_make_ctx_sync(sid, uuid.uuid4())))
        assert msgs == []


class TestUploadSessionLifecycle:
    """E3.7-E3.8: 会话创建/复用。"""

    def test_creates_new_session_for_fresh_session_id(self, upload_client) -> None:
        """E3.7: 新 session_id → 创建新会话。"""
        client, _ = upload_client
        from memory.session_repository import get_in_memory_session_repository

        sid = uuid.uuid4()
        response = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("a.png", io.BytesIO(_png_bytes()), "image/png")},
        )
        assert response.status_code == 200
        repo = get_in_memory_session_repository()
        import asyncio

        session = asyncio.run(repo.get_or_create_session(_make_ctx_sync(sid, uuid.uuid4())))
        assert session.session_id == sid
        assert len(session.messages) == 1

    def test_reuses_existing_session(self, upload_client) -> None:
        """E3.8: 同一 session_id 多次上传 → 消息追加。"""
        client, _ = upload_client
        from memory.session_repository import get_in_memory_session_repository

        sid = uuid.uuid4()
        # 第一次上传
        r1 = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("a.png", io.BytesIO(_png_bytes()), "image/png")},
        )
        assert r1.status_code == 200
        # 第二次上传
        r2 = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("b.jpg", io.BytesIO(b"\xff\xd8\xff" + b"y" * 50), "image/jpeg")},
        )
        assert r2.status_code == 200
        repo = get_in_memory_session_repository()
        import asyncio

        messages = asyncio.run(repo.load_messages(_make_ctx_sync(sid, uuid.uuid4())))
        assert len(messages) == 2


class TestUploadFileIO:
    """E3.9-E3.10: 文件实际写入与原子性。"""

    def test_writes_image_to_disk(self, upload_client) -> None:
        """E3.9: 调用后文件实际写入。"""
        client, tmp = upload_client
        sid = uuid.uuid4()
        payload = b"\x89PNG\r\n\x1a\n" + b"distinct-marker-12345"
        response = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("a.png", io.BytesIO(payload), "image/png")},
        )
        assert response.status_code == 200
        storage_path = Path(response.json()["storage_path"])
        assert storage_path.exists()
        assert storage_path.read_bytes() == payload

    def test_atomic_no_partial_file(self, upload_client) -> None:
        """E3.10: 写入后无 .tmp 残留。"""
        client, tmp = upload_client
        sid = uuid.uuid4()
        response = client.post(
            f"/sessions/{sid}/upload-image",
            files={"file": ("a.png", io.BytesIO(_png_bytes()), "image/png")},
        )
        assert response.status_code == 200
        # 整个 tmp 目录下不应有任何 .tmp 文件
        tmp_files = list(tmp.rglob("*.tmp"))
        assert tmp_files == [], f"unexpected .tmp residue: {tmp_files}"


def _make_ctx_sync(session_id: uuid.UUID, image_id: uuid.UUID):
    """同步 helper：构造 RequestContext。"""
    from core.context import RequestContext

    return RequestContext(
        session_id=session_id,
        image_id=image_id,
        trace_id=uuid.uuid4(),
    )