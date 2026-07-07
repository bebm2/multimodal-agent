"""ExtractedResult schema placeholder.

完整字段抽取逻辑与 Normalizer 在 Epic 2 实现；本模块仅提供最小 Schema，
使 MessageContent union 中的 AssistantResultContent 可安全引用。
"""

from typing import Any

from pydantic import BaseModel, Field, field_validator


class FieldItem(BaseModel):
    """结构化结果中的单个字段项。"""

    key: str = Field(..., description="字段名")
    value: Any = Field(None, description="字段值")
    status: str = Field(
        default="pending_confirmation",
        description="字段状态：confirmed 或 pending_confirmation",
    )
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="置信度，取值 [0,1]",
    )

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str) -> str:
        allowed = {"confirmed", "pending_confirmation"}
        if v not in allowed:
            raise ValueError(f"status must be one of {allowed}, got {v!r}")
        return v


class ExtractedResult(BaseModel):
    """所有结构化输出必须遵循的统一 Schema（AD-6）。

    metadata 必须是 JSON 可序列化对象，避免在 API/持久化阶段失败。
    """

    intent: str = Field(..., description="识别到的用户意图")
    summary: str = Field(..., description="面向用户的自然语言摘要")
    fields: list[FieldItem] = Field(default_factory=list, description="抽取出的字段列表")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="附加元数据，例如命中的规则 ID、来源 provenance 等",
    )

    @field_validator("metadata")
    @classmethod
    def _validate_metadata_json_serializable(cls, v: dict[str, Any]) -> dict[str, Any]:
        import json

        try:
            json.dumps(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"metadata must be JSON serializable: {exc}") from exc
        return v
