"""SessionRepository 抽象与内存实现（Story 1.1 AC-4 / AD-8 / AD-16）。

设计要点：
- ``SessionRepository`` 是异步抽象基类，每个方法的第一个参数均为
  ``RequestContext``（AD-16 跨层显式传递）。
- ``InMemorySessionRepository`` 使用 ``dict[UUID, list[MessageContentUnion]]`` 与
  ``dict[UUID, datetime]`` 作为进程内存储；通过模块级全局变量持有单例
  ``_in_memory_repo_instance``，由 ``get_in_memory_session_repository()`` 工厂暴露，
  与 Story 0.1 的 ``_MESSAGE_CONTENT_ADAPTER`` 模式（messages.py:117）一致。
- ``PostgresSessionRepository`` 在本 Story 仅声明占位 stub，每个方法
  ``raise NotImplementedError("Story 1.3")``，完整 PG 实现由 Story 1.3 落地。
- ``build_session_repository(settings)`` 工厂按 ``settings.SESSION_MODE`` 选择实现。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from core.context import RequestContext
from core.settings import SessionMode, Settings
from schema.messages import MessageContentUnion


class Session(BaseModel):
    """会话元数据 + 当前消息快照。"""

    session_id: UUID = Field(..., description="会话唯一 ID")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="会话首次创建时间（UTC）",
    )
    messages: list[MessageContentUnion] = Field(
        default_factory=list,
        description="会话当前消息列表的快照（与存储对账）",
    )


class SessionRepository(ABC):
    """会话持久化抽象（AD-8）。每个方法第一个参数均为 RequestContext（AD-16）。"""

    @abstractmethod
    async def get_or_create_session(self, ctx: RequestContext) -> Session:
        """按 ``ctx.session_id`` 获取或创建会话，返回 ``Session`` 快照。"""
        raise NotImplementedError

    @abstractmethod
    async def append_message(
        self, ctx: RequestContext, content: MessageContentUnion
    ) -> None:
        """将单条消息追加到会话。AD-11：调用方负责在写入前完成文本/图片拆分。"""
        raise NotImplementedError

    @abstractmethod
    async def load_messages(self, ctx: RequestContext) -> list[MessageContentUnion]:
        """返回会话当前全部消息（按追加顺序）。无消息时返回空列表。"""
        raise NotImplementedError


class InMemorySessionRepository(SessionRepository):
    """进程内内存会话存储（Story 1.1 AC-4）。

    存储结构：
    - ``_messages[session_id]``: ``list[MessageContentUnion]``
    - ``_created_at[session_id]``: ``datetime``

    线程安全说明：Python GIL 保护单条字节码原���性，但复合操作（get-then-set）非原子；
    本 Story 接受这一限制，Story 1.3 引入 AD-19 单进程守卫后不再需要跨进程同步。
    """

    def __init__(self) -> None:
        self._messages: dict[UUID, list[MessageContentUnion]] = {}
        self._created_at: dict[UUID, datetime] = {}

    async def get_or_create_session(self, ctx: RequestContext) -> Session:
        if ctx.session_id not in self._messages:
            self._messages[ctx.session_id] = []
            self._created_at[ctx.session_id] = datetime.now(UTC)
        return Session(
            session_id=ctx.session_id,
            created_at=self._created_at[ctx.session_id],
            messages=list(self._messages[ctx.session_id]),
        )

    async def append_message(
        self, ctx: RequestContext, content: MessageContentUnion
    ) -> None:
        self._messages.setdefault(ctx.session_id, []).append(content)

    async def load_messages(self, ctx: RequestContext) -> list[MessageContentUnion]:
        return list(self._messages.get(ctx.session_id, []))


# 进程内单例（与 Story 0.1 _MESSAGE_CONTENT_ADAPTER 模块级单例模式一致）
_in_memory_repo_instance: InMemorySessionRepository | None = None


def get_in_memory_session_repository() -> InMemorySessionRepository:
    """返回 ``InMemorySessionRepository`` 单例（E2.4）。"""
    global _in_memory_repo_instance
    if _in_memory_repo_instance is None:
        _in_memory_repo_instance = InMemorySessionRepository()
    return _in_memory_repo_instance


def _reset_in_memory_session_repository() -> None:
    """测试辅助：重置单例（仅供 fixture 使用）。"""
    global _in_memory_repo_instance
    _in_memory_repo_instance = None


class PostgresSessionRepository(SessionRepository):
    """PG 向量模式占位 stub（Story 1.3 落地实现）。"""

    async def get_or_create_session(self, ctx: RequestContext) -> Session:
        raise NotImplementedError("Story 1.3")

    async def append_message(
        self, ctx: RequestContext, content: MessageContentUnion
    ) -> None:
        raise NotImplementedError("Story 1.3")

    async def load_messages(self, ctx: RequestContext) -> list[MessageContentUnion]:
        raise NotImplementedError("Story 1.3")


def build_session_repository(settings: Settings) -> SessionRepository:
    """按 ``settings.SESSION_MODE`` 选择实现（E2.6-E2.7）。"""
    if settings.SESSION_MODE == SessionMode.POSTGRES:
        return PostgresSessionRepository()
    return get_in_memory_session_repository()


__all__ = [
    "Session",
    "SessionRepository",
    "InMemorySessionRepository",
    "PostgresSessionRepository",
    "get_in_memory_session_repository",
    "_reset_in_memory_session_repository",
    "build_session_repository",
]