"""Human confirmation gates and the audit trail."""

import json

import pytest

import scouts_cli.utils.safety as safety


@pytest.fixture
def audit_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(safety, "AUDIT_DIR", str(tmp_path))
    monkeypatch.setattr(safety, "generate_confirmation_code",
                        lambda prefix="SEND": f"{prefix}-TEST")
    monkeypatch.delenv("SCOUTS_TERMINAL_CONFIRM", raising=False)
    return tmp_path


def _entries(audit_dir):
    out = []
    for f in audit_dir.glob("audit-*.jsonl"):
        out += [json.loads(line) for line in f.read_text().splitlines()]
    return out


def _no_input(*a, **k):
    raise AssertionError("terminal input() must not be used")


def _send(**kw):
    args = dict(recipient_count=2, subject="Pack meeting", body_preview="Thursday",
                to_count=0, bcc_count=2, org_guid="org-1", member_ids=[5, 6])
    args.update(kw)
    return safety.confirm_send_message(**args)


def test_tty_does_not_enable_terminal_confirmation(audit_dir, monkeypatch):
    monkeypatch.setattr(safety.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(safety, "_show_gui_dialog", lambda **k: None)
    monkeypatch.setattr("builtins.input", _no_input)
    assert _send() == (False, None)


def test_terminal_confirmation_requires_explicit_opt_in(audit_dir, monkeypatch):
    monkeypatch.setenv("SCOUTS_TERMINAL_CONFIRM", "1")
    monkeypatch.setattr(safety, "_show_gui_dialog", _no_input)
    monkeypatch.setattr("builtins.input", lambda prompt="": "SEND-TEST")
    assert _send() == (True, "SEND-TEST")


def test_send_audit_records_org_recipients_and_outcome(audit_dir, monkeypatch):
    monkeypatch.setattr(safety, "_show_gui_dialog", lambda **k: "SEND-TEST")
    confirmed, code = _send()
    assert confirmed
    safety.log_outcome("send-message", code, "sent")
    first, second = _entries(audit_dir)
    assert first["operation"] == "send-message"
    assert first["confirmed"] is True
    assert first["org_guid"] == "org-1"
    assert first["member_ids"] == [5, 6]
    assert first["timestamp"].endswith("+00:00")
    assert second["outcome"] == "sent" and second["confirmation_code"] == "SEND-TEST"


def test_bulk_entry_dialog_names_scouts_and_requirements(audit_dir, monkeypatch):
    shown = {}

    def dialog(title, message, code):
        shown.update(title=title, message=message, code=code)
        return code

    monkeypatch.setattr(safety, "_show_gui_dialog", dialog)
    confirmed, code = safety.confirm_bulk_entry(
        org_guid="org-1", adventure_id=132, version_id=224,
        scouts=["Alex Smith", "Sam Lee"], requirements=["#1 Get to know your den"],
        completion_date="2026-12-14", approve=True, user_ids=[1, 2],
        requirement_ids=[2099],
    )
    assert confirmed and code == "ENTER-TEST"
    for text in ("Alex Smith", "Sam Lee", "#1 Get to know your den",
                 "2026-12-14", "Leader approval: YES"):
        assert text in shown["message"]
    entry = _entries(audit_dir)[0]
    assert entry["operation"] == "bulk-entry"
    assert entry["user_ids"] == [1, 2] and entry["requirement_ids"] == [2099]
    assert entry["approve"] is True


def test_bulk_entry_cancel_is_logged(audit_dir, monkeypatch):
    monkeypatch.setattr(safety, "_show_gui_dialog", lambda **k: "")
    confirmed, _ = safety.confirm_bulk_entry(
        org_guid="org-1", adventure_id=132, version_id=224, scouts=["A"],
        requirements=["#1"], completion_date="2026-12-14", approve=False,
        user_ids=[1], requirement_ids=[2099])
    assert not confirmed
    assert _entries(audit_dir)[0]["confirmed"] is False
