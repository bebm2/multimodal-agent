"""MessageContent discriminated union.

AD-11 约束：
- discriminator tag 固定为字段名 `type`
- role ∈ {user, assistant, system}
- 用户单次回合若同时包含文本与图片，必须拆为两行 messages
"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Discriminator, Field, TypeAdapter, field_validator

from schema.extracted_result import ExtractedResult


class MessageContent(BaseModel):
    """所有消息内容的公共基类。"""

    type: str = Field(..., description="Discriminator tag")
    role: Literal["user", "assistant", "system"] = Field(..., description="消息角色")

    @field_validator("role")
    @classmethod
    def _validate_role(cls, v: str) -> str:
        allowed = {"user", "assistant", "system"}
        if v not in allowed:
            raise ValueError(f"role must be one of {allowed}, got {v!r}")
        return v


class UserTextContent(MessageContent):
    """用户纯文本输入。"""

    type: Literal["user_text"] = "user_text"
    role: Literal["user"] = "user"
    text: str = Field(..., description="用户输入文本")


class UserImageContent(MessageContent):
    """用户上传的图片引用。二进制仅存文件系统，DB 不存图。"""

    type: Literal["user_image"] = "user_image"
    role: Literal["user"] = "user"
    image_id: UUID = Field(..., description="图片唯一 ID")
    storage_path: str = Field(..., description="图片在本地文件系统的存储路径")
    mime_type: str = Field(..., description="图片 MIME 类型，如 image/png")
    width: int | None = Field(default=None, ge=0, description="图片宽度（可选，非负）")
    height: int | None = Field(default=None, ge=0, description="图片高度（可选，非负）")
    size_bytes: int | None = Field(default=None, ge=0, description="图片文件大小（可选，非负）")


class AssistantTextContent(MessageContent):
    """Assistant 非结构化文本：摘要、澄清问题等。"""

    type: Literal["assistant_text"] = "assistant_text"
    role: Literal["assistant"] = "assistant"
    text: str = Field(..., description="Assistant 文本")


class AssistantResultContent(MessageContent):
    """Assistant 返回的结构化结果。"""

    type: Literal["assistant_result"] = "assistant_result"
    role: Literal["assistant"] = "assistant"
    result: ExtractedResult = Field(..., description="符合 AD-6 的结构化结果")


class AssistantClarificationContent(MessageContent):
    """Assistant 主动发起的澄清问题。"""

    type: Literal["assistant_clarification"] = "assistant_clarification"
    role: Literal["assistant"] = "assistant"
    question: str = Field(..., description="澄清问题文本")
    options: list[str] = Field(default_factory=list, description="可选项列表")
    context_image_id: UUID | None = Field(default=None, description="关联的图片 ID")


class SystemEventContent(MessageContent):
    """系统事件：模式切换、规则重载、错误事件等。

    payload 必须是 JSON 可序列化对象（str/int/float/bool/None/list/dict 及其嵌套），
    构造时通过 ``json.dumps`` 进行轻量校验，避免持久化阶段失败。
    """

    type: Literal["system_event"] = "system_event"
    role: Literal["system"] = "system"
    event: str = Field(..., description="事件类型标识")
    payload: dict[str, Any] = Field(default_factory=dict, description="事件载荷")

    @field_validator("payload")
    @classmethod
    def _validate_payload_json_serializable(cls, v: dict[str, Any]) -> dict[str, Any]:
        import json

        try:
            json.dumps(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"payload must be JSON serializable: {exc}") from exc
        return v


# Discriminated union exposed to callers.
MessageContentUnion = Annotated[
    UserTextContent
    | UserImageContent
    | AssistantTextContent
    | AssistantResultContent
    | AssistantClarificationContent
    | SystemEventContent,
    Discriminator("type"),
]

# Module-level TypeAdapter reused across all parse_message_content calls.
_MESSAGE_CONTENT_ADAPTER: TypeAdapter[MessageContentUnion] = TypeAdapter(MessageContentUnion)


def parse_message_content(data: dict[str, Any]) -> MessageContentUnion:
    """根据 discriminator `type` 将 dict 反序列化为对应子类型。"""
    return _MESSAGE_CONTENT_ADAPTER.validate_python(data)


def split_user_turn(
    text: str | None, image: UserImageContent | None
) -> list[MessageContentUnion]:
    """AD-11 强制要求：将单回合的文本与图片拆为两条独立消息。

    返回长度为 0（输入都为空）、1（仅文本或仅图片）或 2（文本+图片）的列表，
    调用方应将其与其它消息一同追加到 messages 列表。

    纯空白文本（strip 后为空）视为空输入，不产生 `UserTextContent` 消息。
    """
    messages: list[MessageContentUnion] = []
    if text is not None and text.strip() != "":
        messages.append(UserTextContent(text=text))
    if image is not None:
        messages.append(image)
    return messages
