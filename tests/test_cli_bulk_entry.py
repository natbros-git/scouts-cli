"""CLI wiring for bulk-entry --approve."""

import json
import sys

import scouts_cli.main as cli


class FakeClient:
    def __init__(self, verbose=False):
        pass


class FakeContext:
    def exists(self):
        return True

    def is_stale(self):
        return False


def _dry_run(monkeypatch, capsys, extra):
    monkeypatch.setattr(cli, "ScoutingClient", FakeClient)
    monkeypatch.setattr(cli, "ScoutContext", FakeContext)
    monkeypatch.setattr(sys, "argv", [
        "scouts", "advancement", "bulk-entry", "--org", "org-1",
        "--adventure", "124", "--version-id", "287", "--users", "111",
        "--requirements", "2632", "--date", "2026-02-15", "--dry-run", *extra])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code in (0, None)
    out = json.loads(capsys.readouterr().out)
    return out["result"]["entries"][0]["requirements"][0]


def test_cli_approve_sends_portal_approval_fields(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, ["--approve"])
    assert req["approved"] is True
    assert "leaderApprovedDate" in req
    assert "leaderApprovedUserId" not in req


def test_cli_without_approve_sends_no_approval(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, [])
    assert "approved" not in req


class WritingClient:
    """Fake API client for a real (non-dry-run) submit."""
    response = []

    def __init__(self, verbose=False):
        self.posted = None

    def get_roster(self, org_guid):
        return {"users": [{"userId": 111, "firstName": "Alex", "lastName": "Smith"}]}

    def get_adventure_requirements(self, adventure_id, version_id):
        return [{"id": 2632, "number": "1", "name": "Do <b>the</b> thing"}]

    def mark_requirements_complete(self, adventure_id, entries):
        WritingClient.posted = entries
        return WritingClient.response


def _submit(monkeypatch, capsys, confirm_result, response):
    shown = {}

    def fake_confirm(**kw):
        shown.update(kw)
        return confirm_result

    WritingClient.posted = None
    WritingClient.response = response
    monkeypatch.setattr(cli, "ScoutingClient", WritingClient)
    monkeypatch.setattr(cli, "ScoutContext", FakeContext)
    monkeypatch.setattr(cli, "confirm_bulk_entry", fake_confirm)
    monkeypatch.setattr(cli, "log_outcome", lambda *a, **k: None)
    monkeypatch.setattr(sys, "argv", [
        "scouts", "advancement", "bulk-entry", "--org", "org-1",
        "--adventure", "124", "--version-id", "287", "--users", "111",
        "--requirements", "2632", "--date", "2026-02-15", "--approve"])
    code = 0
    try:
        cli.main()
    except SystemExit as e:
        code = e.code or 0
    return code, json.loads(capsys.readouterr().out), shown


OK = [{"userId": 111, "status": "Leader Approved", "requirements": [
    {"id": 2632, "status": "Success", "message": "ok"}]}]
PARTIAL = [{"userId": 111, "status": "Started", "requirements": [
    {"id": 2632, "status": "Fail", "message": "Scout is not a member of this unit."}]}]


def test_submit_asks_for_confirmation_with_names(monkeypatch, capsys):
    code, out, shown = _submit(monkeypatch, capsys, (True, "ENTER-X"), OK)
    assert code == 0
    assert shown["scouts"] == ["Alex Smith"]
    assert shown["requirements"] == ["#1 Do the thing"]
    assert shown["approve"] is True
    assert WritingClient.posted is not None
    assert out["metadata"]["summary"]["requirementsUpdated"] == 1


def test_cancelled_submit_writes_nothing(monkeypatch, capsys):
    code, out, _ = _submit(monkeypatch, capsys, (False, None), OK)
    assert code == 0
    assert WritingClient.posted is None
    assert out["result"]["status"] == "cancelled"


def test_real_failures_exit_nonzero(monkeypatch, capsys):
    code, out, _ = _submit(monkeypatch, capsys, (True, "ENTER-X"), PARTIAL)
    assert code == 3
    assert out["metadata"]["summary"]["failures"][0]["requirementId"] == 2632
