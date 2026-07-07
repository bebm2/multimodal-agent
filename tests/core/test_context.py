"""Tests for core.context RequestContext."""

import uuid

import pytest
from pydantic import ValidationError

from core.context import RequestContext


class TestRequestContext:
    """Validate AD-16 RequestContext constraints."""

    def test_required_fields(self) -> None:
        ctx = RequestContext(
            session_id=uuid.uuid4(),
            trace_id=uuid.uuid4(),
        )
        assert ctx.image_id is None
        assert ctx.user_id is None

    def test_all_fields(self) -> None:
        session_id = uuid.uuid4()
        image_id = uuid.uuid4()
        trace_id = uuid.uuid4()
        ctx = RequestContext(
            session_id=session_id,
            image_id=image_id,
            trace_id=trace_id,
            user_id="user-123",
        )
        assert ctx.session_id == session_id
        assert ctx.image_id == image_id
        assert ctx.trace_id == trace_id
        assert ctx.user_id == "user-123"

    def test_missing_session_id_raises(self) -> None:
        with pytest.raises(ValidationError):
            RequestContext(trace_id=uuid.uuid4())

    def test_missing_trace_id_raises(self) -> None:
        with pytest.raises(ValidationError):
            RequestContext(session_id=uuid.uuid4())

    def test_optional_defaults_explicit(self) -> None:
        ctx = RequestContext(session_id=uuid.uuid4(), trace_id=uuid.uuid4())
        assert ctx.image_id is None
        assert ctx.user_id is None

    def test_to_mcp_metadata(self) -> None:
        session_id = uuid.uuid4()
        image_id = uuid.uuid4()
        trace_id = uuid.uuid4()
        ctx = RequestContext(
            session_id=session_id,
            image_id=image_id,
            trace_id=trace_id,
            user_id="user-123",
        )
        metadata = ctx.to_mcp_metadata()
        assert metadata["session_id"] == str(session_id)
        assert metadata["trace_id"] == str(trace_id)
        assert metadata["image_id"] == str(image_id)
        assert metadata["user_id"] == "user-123"

    def test_to_mcp_metadata_with_none_image(self) -> None:
        ctx = RequestContext(
            session_id=uuid.uuid4(),
            trace_id=uuid.uuid4(),
        )
        metadata = ctx.to_mcp_metadata()
        assert metadata["image_id"] is None
