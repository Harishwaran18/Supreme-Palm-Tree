from __future__ import annotations

from palmlink.services.telephony import (
    answer_call,
    dial,
    end_call,
    parse_call_state,
    read_call_state,
    set_mute,
    set_speaker,
)


def test_parse_call_state_idle() -> None:
    state = parse_call_state("  mCallState=0\n  mCallIncomingNumber=\n")
    assert state.state == "idle"
    assert state.number is None
    assert state.active is False


def test_parse_call_state_ringing() -> None:
    state = parse_call_state("  mCallState=1\n  mCallIncomingNumber=+919876543210\n")
    assert state.state == "ringing"
    assert state.number == "+919876543210"
    assert state.incoming is True


def test_parse_call_state_offhook() -> None:
    state = parse_call_state("  mCallState=2\n  mCallIncomingNumber=+911234567890\n")
    assert state.state == "offhook"
    assert state.incoming is False


def test_parse_call_state_dual_sim_ringing_wins() -> None:
    state = parse_call_state("mCallState=2\nmCallState=1\n")
    assert state.state == "ringing"


def test_parse_call_state_empty() -> None:
    assert parse_call_state("").state == "idle"


def test_read_call_state(adb, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_CALL_DUMP", "  mCallState=1\n  mCallIncomingNumber=+919000000000\n")
    state = read_call_state(adb, "R58M12345")
    assert state.state == "ringing"
    assert state.number == "+919000000000"


def test_answer_uses_telecom_when_available(adb) -> None:
    result = answer_call(adb, "R58M12345")
    assert result["ok"] is True
    assert result["strategy"] == "telecom"


def test_answer_falls_back_to_keyevent(adb, clean_env) -> None:
    clean_env.setenv("FAKE_TELECOM_FAIL", "1")
    result = answer_call(adb, "R58M12345")
    assert result["ok"] is True
    assert result["strategy"] == "headset_hook"
    assert result["attempts"][0]["strategy"] == "telecom"


def test_end_call(adb) -> None:
    assert end_call(adb, "R58M12345")["ok"] is True


def test_mute_and_speaker(adb) -> None:
    assert set_mute(adb, "R58M12345", True)["ok"] is True
    assert set_speaker(adb, "R58M12345", False)["ok"] is True


def test_dial_strips_formatting(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    assert dial(adb, "R58M12345", "+91 98765-43210")["ok"] is True
    assert "cmd telecom dial +919876543210" in log.read_text()
