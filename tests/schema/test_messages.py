"""Tests for schema.messages discriminated union."""

import uuid

import pytest
from pydantic import ValidationError
from pydantic import TypeAdapter

from schema.messages import (
    AssistantClarificationContent,
    AssistantResultContent,
    AssistantTextContent,
    MessageContentUnion,
    SystemEventContent,
    UserImageContent,
    UserTextContent,
    parse_message_content,
)


class TestMessageContentUnion:
    """Validate AD-11 constraints on MessageContent."""

    def test_user_text_content(self) -> None:
        data = {"type": "user_text", "role": "user", "text": "hello"}
        msg = parse_message_content(data)
        assert isinstance(msg, UserTextContent)
        assert msg.text == "hello"

    def test_user_image_content(self) -> None:
        image_id = uuid.uuid4()
        data = {
            "type": "user_image",
            "role": "user",
            "image_id": image_id,
            "storage_path": "images/session/test.png",
            "mime_type": "image/png",
        }
        msg = parse_message_content(data)
        assert isinstance(msg, UserImageContent)
        assert msg.image_id == image_id

    def test_assistant_text_content(self) -> None:
        data = {"type": "assistant_text", "role": "assistant", "text": "summary"}
        msg = parse_message_content(data)
        assert isinstance(msg, AssistantTextContent)
        assert msg.text == "summary"

    def test_assistant_result_content(self) -> None:
        data = {
            "type": "assistant_result",
            "role": "assistant",
            "result": {
                "intent": "invoice",
                "summary": "ok",
                "fields": [],
                "metadata": {},
            },
        }
        msg = parse_message_content(data)
        assert isinstance(msg, AssistantResultContent)
        assert msg.result.intent == "invoice"

    def test_assistant_clarification_content(self) -> None:
        data = {
            "type": "assistant_clarification",
            "role": "assistant",
            "question": "what do you want?",
            "options": ["a", "b"],
        }
        msg = parse_message_content(data)
        assert isinstance(msg, AssistantClarificationContent)
        assert msg.question == "what do you want?"

    def test_system_event_content(self) -> None:
        data = {
            "type": "system_event",
            "role": "system",
            "event": "mode_switch",
            "payload": {"to": "memory"},
        }
        msg = parse_message_content(data)
        assert isinstance(msg, SystemEventContent)
        assert msg.event == "mode_switch"

    def test_invalid_role_rejected(self) -> None:
        data = {"type": "user_text", "role": "bot", "text": "hello"}
        with pytest.raises(ValidationError):
            parse_message_content(data)

    def test_unknown_type_rejected(self) -> None:
        data = {"type": "unknown_type", "role": "user"}
        with pytest.raises(ValidationError):
            parse_message_content(data)

    def test_user_text_requires_text(self) -> None:
        data = {"type": "user_text", "role": "user"}
        with pytest.raises(ValidationError):
            parse_message_content(data)

    def test_user_image_requires_storage_path(self) -> None:
        data = {
            "type": "user_image",
            "role": "user",
            "image_id": uuid.uuid4(),
            "mime_type": "image/png",
        }
        with pytest.raises(ValidationError):
            parse_message_content(data)

    def test_type_adapter_roundtrip(self) -> None:
        adapter = TypeAdapter(MessageContentUnion)
        original = UserTextContent(text="hello")
        serialized = original.model_dump(mode="json")
        restored = adapter.validate_python(serialized)
        assert isinstance(restored, UserTextContent)
        assert restored.text == "hello"

    def test_image_dimensions_non_negative(self) -> None:
        """width/height/size_bytes reject negative values (AD-11 / Patch 12)."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            UserImageContent(
                image_id=uuid.uuid4(),
                storage_path="images/session/test.png",
                mime_type="image/png",
                width=-1,
            )

    def test_payload_must_be_json_serializable(self) -> None:
        """SystemEventContent.payload rejects non-JSON values (Patch 13)."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            SystemEventContent(
                event="x",
                payload={"bad": set()},  # set is not JSON serializable
            )

    def test_split_user_turn_text_only(self) -> None:
        """split_user_turn returns single text message when no image."""
        from schema.messages import split_user_turn

        msgs = split_user_turn("hello", None)
        assert len(msgs) == 1
        assert isinstance(msgs[0], UserTextContent)
        assert msgs[0].text == "hello"

    def test_split_user_turn_image_only(self) -> None:
        """split_user_turn returns single image message when no text."""
        from schema.messages import split_user_turn

        img = UserImageContent(
            image_id=uuid.uuid4(),
            storage_path="images/s/x.png",
            mime_type="image/png",
        )
        msgs = split_user_turn(None, img)
        assert len(msgs) == 1
        assert msgs[0] is img

    def test_split_user_turn_both_creates_two_messages(self) -> None:
        """AD-11: text + image in one turn must split into two messages."""
        from schema.messages import split_user_turn

        img = UserImageContent(
            image_id=uuid.uuid4(),
            storage_path="images/s/x.png",
            mime_type="image/png",
        )
        msgs = split_user_turn("hello", img)
        assert len(msgs) == 2
        assert isinstance(msgs[0], UserTextContent)
        assert msgs[0].text == "hello"
        assert msgs[1] is img

    def test_split_user_turn_empty_returns_empty(self) -> None:
        """split_user_turn with no text and no image returns empty list."""
        from schema.messages import split_user_turn

        assert split_user_turn(None, None) == []
        assert split_user_turn("", None) == []


class TestSplitUserTurn:
    """E4.1-E4.2: split_user_turn 拆分与空白跳过。"""

    def test_split_user_turn_returns_two_messages_for_text_and_image(self) -> None:
        """E4.1: 同时提供文本和图片时拆分为两条消息（AD-11）。"""
        from schema.messages import split_user_turn

        img = UserImageContent(
            image_id=uuid.uuid4(),
            storage_path="images/s/x.png",
            mime_type="image/png",
        )
        msgs = split_user_turn("hello", img)
        assert len(msgs) == 2
        assert isinstance(msgs[0], UserTextContent)
        assert msgs[0].text == "hello"
        assert msgs[1] is img

    def test_split_user_turn_skips_whitespace_text(self) -> None:
        """E4.2: 纯空白文本不产生 UserTextContent。"""
        from schema.messages import split_user_turn

        img = UserImageContent(
            image_id=uuid.uuid4(),
            storage_path="images/s/x.png",
            mime_type="image/png",
        )
        for text in ("", "   ", "\t\n"):
            msgs = split_user_turn(text, img)
            assert len(msgs) == 1
            assert isinstance(msgs[0], UserImageContent)
            assert not any(isinstance(m, UserTextContent) for m in msgs)

    def test_user_image_content_round_trip_via_parse_message_content(self) -> None:
        """E4.3: UserImageContent 序列化后可被 parse_message_content 还原。"""
        from schema.messages import split_user_turn

        original = UserImageContent(
            image_id=uuid.uuid4(),
            storage_path="images/session/test.png",
            mime_type="image/png",
            size_bytes=1024,
        )
        serialized = original.model_dump(mode="json")
        restored = parse_message_content(serialized)
        assert isinstance(restored, UserImageContent)
        assert restored.image_id == original.image_id
        assert restored.storage_path == original.storage_path
        assert restored.mime_type == original.mime_type
        assert restored.size_bytes == original.size_bytes
