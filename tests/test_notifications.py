from __future__ import annotations

from palmlink.services.notifications import list_notifications, parse_notifications

DUMP = """Notification List:
  NotificationRecord(0x0a1b2c3d: pkg=com.whatsapp user=0 id=101 tag=null when=1700000000000 channel=messages category=msg key=0|com.whatsapp|101|null|10123)
    extras={
      android.title=String (Harish)
      android.text=String (Dinner at 8?)
    }
    groupSummary=false
    ongoing=false
  NotificationRecord(0x0a1b2c4e: pkg=com.google.android.dialer user=0 id=7 tag=null when=1700000001000 channel=incoming_call category=call key=0|com.google.android.dialer|7|null|10124)
    extras={
      android.title=String (Incoming call)
      android.text=String (+91 98765 43210)
    }
    ongoing=true
"""


def test_parse_notifications() -> None:
    items = parse_notifications(DUMP)
    assert len(items) == 2
    dialer, whatsapp = items
    assert whatsapp.package == "com.whatsapp"
    assert whatsapp.title == "Harish"
    assert whatsapp.text == "Dinner at 8?"
    assert whatsapp.is_call is False
    assert dialer.is_call is True
    assert dialer.ongoing is True


def test_parse_notifications_sorted_newest_first() -> None:
    items = parse_notifications(DUMP)
    assert [item.when for item in items] == [1700000001000, 1700000000000]


def test_parse_notifications_empty() -> None:
    assert parse_notifications("") == []
    assert parse_notifications("Notification List:\n") == []


def test_parse_notifications_tolerates_unknown_lines() -> None:
    dump = "  NotificationRecord(0x1: pkg=com.example user=0 id=5 tag=null\n    random=value\n"
    items = parse_notifications(dump)
    assert len(items) == 1
    assert items[0].package == "com.example"
    assert items[0].title == ""


def test_list_notifications(adb) -> None:
    items = list_notifications(adb, "R58M12345")
    assert len(items) == 2
    assert items[0].as_dict()["package"] == "com.google.android.dialer"
