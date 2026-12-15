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


def test_outcome_can_record_targets(audit_dir):
    safety.log_outcome("bulk-entry", None, "written",
                       targets={"org_guid": "org-1", "user_ids": [1]})
    (entry,) = _entries(audit_dir)
    assert entry["outcome"] == "written"
    assert entry["org_guid"] == "org-1" and entry["user_ids"] == [1]


def test_there_is_no_bulk_entry_confirmation():
    assert not hasattr(safety, "confirm_bulk_entry")
