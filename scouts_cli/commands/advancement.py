"""Advancement commands for bulk entry and status."""

import sys
from datetime import date


# Message the API returns (inside a 207 response) for non-actionable items
# such as the "Check out this resource page" link (requirement number null).
NOT_UPDATABLE_MESSAGE = "This requirement should not be updated."


def summarize_bulk_results(response) -> dict:
    """Summarize the per-scout, per-requirement results of a bulk entry.

    The endpoint answers 207 Multi-Status: each scout has an adventure
    status and each requirement a "Success" or "Fail". Fails on
    non-actionable items are expected and counted as skipped.
    """
    summary = {
        "scouts": 0,
        "adventureStatuses": {},
        "requirementsUpdated": 0,
        "requirementsSkipped": 0,
        "failures": [],
    }
    if not isinstance(response, list):
        return summary
    for scout in response:
        if not isinstance(scout, dict):
            continue
        summary["scouts"] += 1
        status = scout.get("status") or "Unknown"
        summary["adventureStatuses"][status] = (
            summary["adventureStatuses"].get(status, 0) + 1)
        for req in scout.get("requirements") or []:
            if req.get("status") == "Success":
                summary["requirementsUpdated"] += 1
            elif req.get("message") == NOT_UPDATABLE_MESSAGE:
                summary["requirementsSkipped"] += 1
            else:
                summary["failures"].append({
                    "userId": scout.get("userId"),
                    "requirementId": req.get("id"),
                    "message": req.get("message"),
                })
    return summary


class AdvancementCommands:
    """Commands for managing scout advancement."""

    def __init__(self, client):
        self.client = client

    def get_user_requirements(self, org_guid: str, adventure_id: int,
                              member_ids: list) -> list:
        """Get current advancement status for scouts on an adventure."""
        return self.client.get_user_requirements(org_guid, adventure_id, member_ids)

    def bulk_entry(self, adventure_id: int, org_guid: str, version_id: int,
                   user_ids: list, requirement_ids: list,
                   completion_date: str = None, note: str = None,
                   approve: bool = False, dry_run: bool = False) -> list:
        """Mark requirements complete for multiple scouts.

        Args:
            adventure_id: Adventure ID
            org_guid: Organization GUID
            version_id: Adventure version ID
            user_ids: List of scout user IDs (NOT member IDs)
            requirement_ids: List of requirement IDs to mark complete
            completion_date: Date completed (YYYY-MM-DD), defaults to today
            note: Optional comment body
            approve: If True, also mark as leader-approved. The payload matches
                the portal's Unit Quick Entry with "Mark as Approved" checked;
                the server records the signed-in user as the approver.
            dry_run: If True, show what would be sent without submitting

        Returns:
            List of result dicts (or preview dicts if dry_run)
        """
        if not completion_date:
            completion_date = date.today().isoformat()

        today = date.today().isoformat()

        entries = []
        for user_id in user_ids:
            requirements = []
            for req_id in requirement_ids:
                req = {
                    "id": req_id,
                    "dateCompleted": completion_date,
                    "markedCompletedDate": today,
                    "started": True,
                    "completed": True,
                }
                if approve:
                    req["approved"] = True
                    req["leaderApprovedDate"] = today
                if note:
                    req["comments"] = {
                        "subject": "Bulk Entry Comment",
                        "body": note
                    }
                requirements.append(req)

            entries.append({
                "organizationGuid": org_guid,
                "userId": user_id,
                "versionId": version_id,
                "requirements": requirements,
            })

        if dry_run:
            return {
                "dry_run": True,
                "adventure_id": adventure_id,
                "scout_count": len(user_ids),
                "requirement_count": len(requirement_ids),
                "completion_date": completion_date,
                "note": note,
                "approve": approve,
                "entries": entries,
            }

        # Confirm before submitting
        print(
            f"Submitting {len(requirement_ids)} requirement(s) for "
            f"{len(user_ids)} scout(s) on adventure {adventure_id}...",
            file=sys.stderr
        )

        return self.client.mark_requirements_complete(adventure_id, entries)
