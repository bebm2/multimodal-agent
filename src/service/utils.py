from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from langchain_core.messages import (
    ChatMessage as LangchainChatMessage,
)

from schema import ChatMessage


def convert_message_content_to_string(content: str | list[str | dict]) -> str:
    if isinstance(content, str):
        return content
    text: list[str] = []
    for content_item in content:
        if isinstance(content_item, str):
            text.append(content_item)
            continue
        if content_item["type"] == "text":
            text.append(content_item["text"])
    return "".join(text)


def langchain_to_chat_message(message: BaseMessage) -> ChatMessage:
    """Create a ChatMessage from a LangChain message."""
    match message:
        case HumanMessage():
            human_message = ChatMessage(
                type="human",
                content=convert_message_content_to_string(message.content),
            )
            return human_message
        case AIMessage():
            ai_message = ChatMessage(
                type="ai",
                content=convert_message_content_to_string(message.content),
            )
            if message.tool_calls:
                ai_message.tool_calls = message.tool_calls
            if message.response_metadata:
                ai_message.response_metadata = message.response_metadata
            return ai_message
        case ToolMessage():
            tool_message = ChatMessage(
                type="tool",
                content=convert_message_content_to_string(message.content),
                tool_call_id=message.tool_call_id,
            )
            return tool_message
        case LangchainChatMessage():
            if message.role == "custom":
                custom_message = ChatMessage(
                    type="custom",
                    content="",
                    custom_data=message.content[0],
                )
                return custom_message
            else:
                raise ValueError(f"Unsupported chat message role: {message.role}")
        case _:
            raise ValueError(f"Unsupported message type: {message.__class__.__name__}")


def remove_tool_calls(content: str | list[str | dict]) -> str | list[str | dict]:
    """Remove tool calls from content."""
    if isinstance(content, str):
        return content
    # Currently only Anthropic models stream tool calls, using content item type tool_use.
    return [
        content_item
        for content_item in content
        if isinstance(content_item, str) or content_item["type"] != "tool_use"
    ]


# ==============================================================================
# Story 1.1 AC-3: 图片上传校验
# ==============================================================================

#: 10 MB 上限（UX-DR8）。
MAX_IMAGE_SIZE_BYTES: int = 10 * 1024 * 1024

#: 扩展名 → 合法 MIME 类型集合。覆盖 UX-DR8 要求的 JPG/PNG/WebP/GIF + Story 0.1
#: ImageStore 白名单的 bmp/tiff/heic/heif。每条映射是 set 而非单值，便于未来加入
#: 同扩展多 MIME（如 heif/heic 容器变体）。
_ALLOWED_MIME_BY_EXT: dict[str, set[str]] = {
    "png": {"image/png"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "webp": {"image/webp"},
    "gif": {"image/gif"},
    "bmp": {"image/bmp"},
    "tiff": {"image/tiff"},
    "heic": {"image/heic"},
    "heif": {"image/heif"},
}


class UploadValidationError(ValueError):
    """AC-3 错误信封基础异常。"""

    #: 固定枚举 error_code，由子类覆盖。
    error_code: str = "UPLOAD_VALIDATION_ERROR"

    def __init__(self, message: str, *, detail: dict | None = None) -> None:
        super().__init__(message)
        self.detail: dict = detail or {}

    def to_envelope(self) -> dict:
        """构造 AC-3 错误信封。"""
        return {
            "error_code": self.error_code,
            "message": str(self),
            "detail": self.detail,
        }


class InvalidImageFormatError(UploadValidationError):
    error_code = "INVALID_IMAGE_FORMAT"


class MimeMismatchError(UploadValidationError):
    error_code = "MIME_MISMATCH"


class ImageTooLargeError(UploadValidationError):
    error_code = "IMAGE_TOO_LARGE"


def _extract_extension(filename: str) -> str:
    """从文件名提取并校验扩展名（在白名单内）。"""
    if not filename:
        raise InvalidImageFormatError(
            "filename is required",
            detail={"field": "filename"},
        )
    if "." not in filename:
        raise InvalidImageFormatError(
            f"filename has no extension: {filename!r}",
            detail={"filename": filename},
        )
    ext = filename.rsplit(".", 1)[-1].lower().strip()
    if ext not in _ALLOWED_MIME_BY_EXT:
        raise InvalidImageFormatError(
            f"image extension must be one of {sorted(_ALLOWED_MIME_BY_EXT)}, "
            f"got {ext!r}",
            detail={
                "extension": ext,
                "allowed": sorted(_ALLOWED_MIME_BY_EXT),
            },
        )
    return ext


def validate_image_upload(
    filename: str,
    content_type: str,
    size_bytes: int,
) -> tuple[str, str]:
    """AC-3 上传校验。

    Args:
        filename: 原始文件名（含扩展名）。
        content_type: HTTP Content-Type 头（含可选 ``; charset=...`` 后缀）。
        size_bytes: 文件字节数。

    Returns:
        ``(canonical_ext, mime_type)`` 元组。``canonical_ext`` 已 lower/strip，
        ``mime_type`` 已剥离参数。

    Raises:
        InvalidImageFormatError: 扩展名不在白名单。
        MimeMismatchError: MIME 与扩展名不匹配。
        ImageTooLargeError: 文件超过 ``MAX_IMAGE_SIZE_BYTES``。
    """
    # 大小优先校验：先排除超大文件，避免扩展名校验的额外开销
    if size_bytes > MAX_IMAGE_SIZE_BYTES:
        raise ImageTooLargeError(
            f"image too large: {size_bytes} > {MAX_IMAGE_SIZE_BYTES}",
            detail={
                "size_bytes": size_bytes,
                "max_bytes": MAX_IMAGE_SIZE_BYTES,
            },
        )

    ext = _extract_extension(filename)

    # 剥离 Content-Type 参数（如 ``; charset=utf-8``）并小写化
    content_type_clean = (content_type or "").split(";", 1)[0].strip().lower()
    allowed_mimes = _ALLOWED_MIME_BY_EXT[ext]
    if content_type_clean not in allowed_mimes:
        raise MimeMismatchError(
            f"MIME {content_type_clean!r} does not match extension {ext!r}",
            detail={
                "extension": ext,
                "content_type": content_type_clean,
                "allowed_mimes": sorted(allowed_mimes),
            },
        )

    return ext, content_type_clean
