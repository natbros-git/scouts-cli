"""Summarizing the 207 Multi-Status response from bulk entry."""

from scouts_cli.commands.advancement import summarize_bulk_results

# Shape returned by POST /advancements/v2/youth/adventures/{id}/requirements
# (status 207), with synthetic ids.
RESPONSE = [
    {"userId": 1, "adventureId": 132, "status": "Leader Approved",
     "requirements": [
         {"id": 10, "status": "Success", "message": "Advancement requirement updated successfully."},
         {"id": 11, "status": "Success", "message": "Advancement requirement updated successfully."},
         {"id": 99, "status": "Fail", "message": "This requirement should not be updated."},
     ]},
    {"userId": 2, "adventureId": 132, "status": "Started",
     "requirements": [
         {"id": 10, "status": "Success", "message": "Advancement requirement updated successfully."},
         {"id": 11, "status": "Fail", "message": "Scout is not a member of this unit."},
         {"id": 99, "status": "Fail", "message": "This requirement should not be updated."},
     ]},
]


def test_summary_counts_success_skipped_and_failures():
    s = summarize_bulk_results(RESPONSE)
    assert s["scouts"] == 2
    assert s["requirementsUpdated"] == 3
    assert s["requirementsSkipped"] == 2
    assert s["adventureStatuses"] == {"Leader Approved": 1, "Started": 1}
    assert s["failures"] == [
        {"userId": 2, "requirementId": 11, "message": "Scout is not a member of this unit."}
    ]


def test_summary_with_no_real_failures_is_clean():
    s = summarize_bulk_results(RESPONSE[:1])
    assert s["failures"] == []


def test_summary_tolerates_non_list_responses():
    s = summarize_bulk_results({"message": "ok"})
    assert s["scouts"] == 0 and s["failures"] == []
