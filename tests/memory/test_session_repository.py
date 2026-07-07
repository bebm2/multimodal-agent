"""Tests for memory.session_repository (Story 1.1 AC-4)."""

import uuid

import pytest

from core.context import RequestContext
from core.settings import SessionMode
from memory.session_repository import (
    InMemorySessionRepository,
    PostgresSessionRepository,
    Session,
    SessionRepository,
    build_session_repository,
    get_in_memory_session_repository,
)
from schema.messages import (
    AssistantTextContent,
    UserImageContent,
    UserTextContent,
)


def _make_ctx(session_id: uuid.UUID | None = None) -> RequestContext:
    return RequestContext(
        session_id=session_id or uuid.uuid4(),
        trace_id=uuid.uuid4(),
    )


class TestInMemorySessionRepository:
    """E2.1-E2.3: InMemory 实现行为正确。"""

    @pytest.mark.asyncio
    async def test_get_or_create_returns_same_session(self) -> None:
        """E2.1: 同 session_id 两次调用返回同一对象（messages 一致）。"""
        store = InMemorySessionRepository()
        ctx = _make_ctx()
        s1 = await store.get_or_create_session(ctx)
        s2 = await store.get_or_create_session(ctx)
        assert s1.session_id == s2.session_id
        assert s1.created_at == s2.created_at
        assert s1.messages == s2.messages

    @pytest.mark.asyncio
    async def test_append_message_persists(self) -> None:
        """E2.2: append_message 后 load_messages 能取回。"""
        store = InMemorySessionRepository()
        ctx = _make_ctx()
        msg = UserTextContent(text="hello")
        await store.append_message(ctx, msg)
        loaded = await store.load_messages(ctx)
        assert len(loaded) == 1
        assert loaded[0] == msg

    @pytest.mark.asyncio
    async def test_append_message_order_preserved(self) -> None:
        """E2.3: 顺序与追加顺序一致。"""
        store = InMemorySessionRepository()
        ctx = _make_ctx()
        msgs = [
            UserTextContent(text="first"),
            UserImageContent(
                image_id=uuid.uuid4(),
                storage_path=f"/tmp/{uuid.uuid4()}.png",
                mime_type="image/png",
            ),
            AssistantTextContent(text="reply"),
        ]
        for m in msgs:
            await store.append_message(ctx, m)
        loaded = await store.load_messages(ctx)
        assert loaded == msgs


class TestSingletonFactory:
    """E2.4: get_in_memory_session_repository 返回单例。"""

    def test_returns_same_instance(self) -> None:
        """E2.4: 两次调用拿到同一实例（共享底层 dict）。"""
        r1 = get_in_memory_session_repository()
        r2 = get_in_memory_session_repository()
        assert r1 is r2


class TestPostgresStub:
    """E2.5: PostgresSessionRepository stub 抛 NotImplementedError 且信息含 'Story 1.3'。"""

    @pytest.mark.asyncio
    async def test_get_or_create_raises(self) -> None:
        stub = PostgresSessionRepository()
        with pytest.raises(NotImplementedError, match="Story 1.3"):
            await stub.get_or_create_session(_make_ctx())

    @pytest.mark.asyncio
    async def test_append_message_raises(self) -> None:
        stub = PostgresSessionRepository()
        with pytest.raises(NotImplementedError, match="Story 1.3"):
            await stub.append_message(_make_ctx(), UserTextContent(text="x"))

    @pytest.mark.asyncio
    async def test_load_messages_raises(self) -> None:
        stub = PostgresSessionRepository()
        with pytest.raises(NotImplementedError, match="Story 1.3"):
            await stub.load_messages(_make_ctx())


class TestBuildSessionRepository:
    """E2.6-E2.7: build_session_repository 按 SESSION_MODE 选择实现。"""

    def test_returns_in_memory_for_memory_mode(self) -> None:
        """E2.6: SESSION_MODE=memory 返回 InMemorySessionRepository。"""

        class _FakeSettings:
            SESSION_MODE = SessionMode.MEMORY

        repo = build_session_repository(_FakeSettings())  # type: ignore[arg-type]
        assert isinstance(repo, InMemorySessionRepository)

    def test_returns_postgres_stub_for_postgres_mode(self) -> None:
        """E2.7: SESSION_MODE=postgres 返回 PostgresSessionRepository stub。"""

        class _FakeSettings:
            SESSION_MODE = SessionMode.POSTGRES

        repo = build_session_repository(_FakeSettings())  # type: ignore[arg-type]
        assert isinstance(repo, PostgresSessionRepository)


class TestSessionModel:
    """验证 Session Pydantic 模型字段。"""

    def test_session_round_trip(self) -> None:
        sid = uuid.uuid4()
        s = Session(session_id=sid)
        assert s.session_id == sid
        assert s.messages == []
        assert s.created_at is not None


class TestSessionRepositoryIsAbstract:
    """SessionRepository 不能被直接实例化。"""

    def test_cannot_instantiate_abc(self) -> None:
        with pytest.raises(TypeError):
            SessionRepository()  # type: ignore[abstract]