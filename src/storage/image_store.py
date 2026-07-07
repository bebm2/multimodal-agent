"""本地文件系统图片存储（AD-4）。

本模块在 Story 0.1 中仅负责 image_storage_root 初始化与路径生成；
完整读写逻辑在 Epic 1 Story 3 实现。
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from uuid import UUID

# Whitelist of permitted image extensions. Anything else is rejected to avoid
# path traversal via the `ext` argument (e.g. "../../etc/passwd").
_ALLOWED_EXTS = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff", "heic", "heif"}
# Cap: 当前白名单最长为 4（jpeg），预留 16 字符以支持未来加入更长的扩展名
# （例如 jpeg2000、avif）。如未来需要更长扩展名，调整此处上限即可。
_EXT_PATTERN = re.compile(r"^[A-Za-z0-9]{1,16}$")


class ImageStore:
    """本地文件系统图片存储。"""

    def __init__(self, root: str | Path) -> None:
        try:
            self.root = Path(root).expanduser().resolve()
        except OSError as exc:
            raise RuntimeError(
                f"Cannot resolve IMAGE_STORAGE_ROOT={root!r}: {exc}"
            ) from exc

    def ensure_root(self) -> Path:
        """确保根目录存在且可写；不存在则自动创建。"""
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except FileExistsError as exc:
            raise RuntimeError(f"IMAGE_STORAGE_ROOT is not a directory: {self.root}") from exc
        if not self.root.is_dir():
            raise RuntimeError(f"IMAGE_STORAGE_ROOT is not a directory: {self.root}")
        if not os.access(self.root, os.W_OK):
            raise RuntimeError(f"IMAGE_STORAGE_ROOT is not a writable directory: {self.root}")
        return self.root

    @staticmethod
    def _validate_uuid(value: UUID | str, name: str) -> str:
        """强制要求传入值为合法 UUID（字符串或 UUID 实例），拒绝路径分隔符。"""
        if isinstance(value, UUID):
            return str(value)
        if not isinstance(value, str):
            raise TypeError(f"{name} must be UUID or str, got {type(value).__name__}")
        try:
            UUID(value)
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"{name} must be a valid UUID string, got {value!r}") from exc
        return value

    @staticmethod
    def _validate_ext(ext: str) -> str:
        """扩展��必须在白名单内且不含路径分隔符。"""
        cleaned = ext.lstrip(".").lower()
        if not _EXT_PATTERN.match(cleaned) or cleaned not in _ALLOWED_EXTS:
            raise ValueError(
                f"image extension must be one of {sorted(_ALLOWED_EXTS)}, got {ext!r}"
            )
        return cleaned

    def image_path(self, session_id: UUID | str, image_id: UUID | str, ext: str) -> Path:
        """按约定生成图片路径：{root}/{session_id}/{image_id}.{ext}。"""
        safe_session = self._validate_uuid(session_id, "session_id")
        safe_image = self._validate_uuid(image_id, "image_id")
        safe_ext = self._validate_ext(ext)

        session_dir = self.root / safe_session
        target = session_dir / f"{safe_image}.{safe_ext}"

        # Defence in depth (call 1): before touching the filesystem,
        # confirm the resolved path stays under self.root.
        resolved_before = target.resolve()
        try:
            resolved_before.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(
                f"resolved image path escapes IMAGE_STORAGE_ROOT: {resolved_before}"
            ) from exc

        try:
            session_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise RuntimeError(
                f"Cannot create session directory {session_dir}: {exc}"
            ) from exc

        # Defence in depth (call 2): after mkdir, re-resolve to defend against
        # a planted symlink at ``self.root/<session_id>`` that resolved_before
        # could not see (since the directory did not yet exist). If a symlink
        # now points outside self.root, refuse the path.
        resolved_after = target.resolve()
        try:
            resolved_after.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(
                f"resolved image path escapes IMAGE_STORAGE_ROOT after mkdir: "
                f"{resolved_after}"
            ) from exc

        return target

    def save(
        self,
        session_id: UUID | str,
        image_id: UUID | str,
        ext: str,
        data: bytes,
    ) -> Path:
        """原子写入图片到 ``{root}/{session_id}/{image_id}.{ext}``（Story 1.1 AC-7）。

        实现策略：
        - 复用 ``image_path()`` 完成路径生成与全部防御（UUID 校验、扩展名白名单、
          路径遍历二次防御），不绕过、不重写校验。
        - 写入临时文件 ``{name}.tmp`` 后 ``os.replace()`` 到目标路径，避免半写文件
          被并发读请求读到。
        - 空字节直接拒绝（避免生成 0 字节文件）。
        - 写入失败清理临时文件，``OSError`` 转为 ``RuntimeError``，与 ``__init__`` 风格一致。

        Returns:
            写入后的最终文件路径。

        Raises:
            ValueError: ``data`` 为空，或 ``session_id`` / ``image_id`` / ``ext`` 不合法。
            RuntimeError: 文件系统写入失败。
        """
        if not data:
            raise ValueError("empty data")

        target = self.image_path(session_id, image_id, ext)
        tmp_path = target.parent / f"{target.name}.tmp"

        try:
            with open(tmp_path, "wb") as f:
                f.write(data)
            os.replace(tmp_path, target)
        except OSError as exc:
            # Best-effort cleanup: 若 tmp 残留则删除，避免下次 save 撞车
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise RuntimeError(
                f"Failed to save image to {target}: {exc}"
            ) from exc

        return target
