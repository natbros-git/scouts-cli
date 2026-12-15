"""Payload tests for advancement bulk-entry."""

from datetime import date

import pytest

from scouts_cli.client.errors import ValidationError
from scouts_cli.commands.advancement import AdvancementCommands


class RecordingClient:
    def __init__(self):
        self.calls = []

    def mark_requirements_complete(self, adventure_id, entries):
        self.calls.append((adventure_id, entries))
        return [{"status": "ok"}]


def _run(**overrides):
    client = RecordingClient()
    kwargs = dict(
        adventure_id=124, org_guid="org-1", version_id=287,
        user_ids=[111, 222], requirement_ids=[2632, 2633],
        completion_date="2026-02-15",
    )
    kwargs.update(overrides)
    AdvancementCommands(client).bulk_entry(**kwargs)
    assert len(client.calls) == 1
    return client.calls[0][1]


def test_approve_marks_every_requirement_leader_approved():
    entries = _run(approve=True, approver_user_id=999)
    today = date.today().isoformat()
    reqs = [r for e in entries for r in e["requirements"]]
    assert len(reqs) == 4
    for r in reqs:
        assert r["approved"] is True
        assert r["leaderApprovedDate"] == today
        assert r["leaderApprovedUserId"] == 999
        assert r["completed"] is True
        assert r["dateCompleted"] == "2026-02-15"


def test_without_approve_no_approval_fields_are_sent():
    entries = _run()
    for r in (r for e in entries for r in e["requirements"]):
        assert "approved" not in r
        assert "leaderApprovedDate" not in r
        assert "leaderApprovedUserId" not in r


def test_approve_requires_the_approving_leader_user_id():
    with pytest.raises(ValidationError):
        _run(approve=True, approver_user_id=None)


def test_dry_run_shows_approval_fields_without_submitting():
    client = RecordingClient()
    result = AdvancementCommands(client).bulk_entry(
        adventure_id=124, org_guid="org-1", version_id=287,
        user_ids=[111], requirement_ids=[2632], completion_date="2026-02-15",
        approve=True, approver_user_id=999, dry_run=True,
    )
    assert client.calls == []
    req = result["entries"][0]["requirements"][0]
    assert req["approved"] is True and req["leaderApprovedUserId"] == 999
