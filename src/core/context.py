"""跨层上下文载体（AD-16）。

RequestContext 必须作为显式参数在 RuleEngine、LangGraph nodes、MCPClient、
SessionRepository 之间传递；contextvars 仅作只读镜像。
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class RequestContext(BaseModel):
    """单次请求的跨层追踪与审计上下文。"""

    session_id: UUID = Field(..., description="会话唯一 ID")
    image_id: UUID | None = Field(default=None, description="当前处理的图片 ID")
    trace_id: UUID = Field(..., description="单次请求/调用的追踪 ID")
    user_id: str | None = Field(default=None, description="业务用户标识")

    def to_mcp_metadata(self) -> dict:
        """序列化为 MCP request metadata 字段（AD-16）。"""
        return {
            "session_id": str(self.session_id),
            "trace_id": str(self.trace_id),
            "image_id": str(self.image_id) if self.image_id else None,
            "user_id": self.user_id,
        }
