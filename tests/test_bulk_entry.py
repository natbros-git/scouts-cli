"""Payload tests for advancement bulk-entry."""

from datetime import date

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


# Key set the Internet Advancement "Unit Quick Entry - Adventures" page sends
# with "Mark as Approved" checked (captured from the portal, 2026-12-15).
PORTAL_APPROVE_KEYS = {
    "id", "markedCompletedDate", "dateCompleted", "started", "completed",
    "approved", "leaderApprovedDate",
}


def test_approve_matches_the_portal_quick_entry_payload():
    entries = _run(approve=True)
    today = date.today().isoformat()
    reqs = [r for e in entries for r in e["requirements"]]
    assert len(reqs) == 4
    for r in reqs:
        assert set(r) == PORTAL_APPROVE_KEYS
        assert r["approved"] is True
        assert r["leaderApprovedDate"] == today
        assert r["markedCompletedDate"] == today
        assert r["dateCompleted"] == "2026-02-15"
        assert r["started"] is True and r["completed"] is True
    for e in entries:
        assert set(e) == {"organizationGuid", "userId", "versionId", "requirements"}


def test_without_approve_no_approval_fields_are_sent():
    entries = _run()
    for r in (r for e in entries for r in e["requirements"]):
        assert set(r) == PORTAL_APPROVE_KEYS - {"approved", "leaderApprovedDate"}


def test_dry_run_shows_approval_fields_without_submitting():
    client = RecordingClient()
    result = AdvancementCommands(client).bulk_entry(
        adventure_id=124, org_guid="org-1", version_id=287,
        user_ids=[111], requirement_ids=[2632], completion_date="2026-02-15",
        approve=True, dry_run=True,
    )
    assert client.calls == []
    assert result["entries"][0]["requirements"][0]["approved"] is True
