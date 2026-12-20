from __future__ import annotations

from palmlink.services.messages import (
    list_messages,
    list_threads,
    parse_content_rows,
    parse_messages,
    send_message,
)

ROWS = """Row: 0 _id=3, address=+919876543210, body=See you at 8, date=1700000002000, type=1, read=1
Row: 1 _id=2, address=+919876543210, body=On my way, date=1700000001000, type=2, read=1
Row: 2 _id=1, address=+911234567890, body=Your OTP is 4321, date=1700000000000, type=1, read=0
"""


def test_parse_content_rows() -> None:
    rows = parse_content_rows(ROWS)
    assert len(rows) == 3
    assert rows[0]["_id"] == "3"
    assert rows[0]["body"] == "See you at 8"


def test_parse_messages_sorted_newest_first() -> None:
    messages = parse_messages(ROWS)
    assert [message.id for message in messages] == [3, 2, 1]
    assert messages[0].type_label == "inbox"
    assert messages[1].type_label == "sent"
    assert messages[1].incoming is False
    assert messages[2].read is False


def test_parse_messages_ignores_noise() -> None:
    assert parse_messages("No result found.\n") == []


def test_list_messages(adb) -> None:
    messages = list_messages(adb, "R58M12345")
    assert len(messages) == 3
    assert messages[0].address == "+919876543210"


def test_list_threads_groups_by_address(adb) -> None:
    threads = list_threads(adb, "R58M12345")
    assert len(threads) == 2
    assert threads[0].address == "+919876543210"
    assert threads[0].count == 2
    assert threads[1].unread == 1
    assert threads[0].as_dict()["latest"]["body"] == "See you at 8"


def test_send_message_opens_composer(adb) -> None:
    result = send_message(adb, "R58M12345", "+919876543210", "Hello there")
    assert result["ok"] is True
    assert result["method"] == "compose"
    assert result["delivered"] is False
    assert "companion" in result["hint"]
