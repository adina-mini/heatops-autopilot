"""
Turns a risk classification into a decided action, then executes and
logs it. "Execute" is simulated for the hackathon (print + audit log
line) - the pitch doc explicitly says simulated actions are fine as
long as they're clearly demonstrated as workflow automation, so we're
not pretending to send a real webhook or SMS.

This is deliberately configurable/deterministic too, same spirit as
risk_engine.py: the ACTION_POLICY dict is OUR product policy, an org
could remap it to their own procedures.
"""

import json
from datetime import datetime, timezone

AUDIT_LOG_PATH = "audit_log.jsonl"

ACTION_POLICY = {
    "LOW": "no_action_required",
    "MODERATE": "monitor_conditions",
    "HIGH": "notify_supervisor",
    "CRITICAL": "reschedule_outdoor_work_and_notify_supervisor",
}


def decide_action(risk_level: str) -> str:
    """Deterministic mapping from risk level to an operational action."""
    return ACTION_POLICY.get(risk_level, "no_action_required")


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def execute_action(site: dict, risk_result: dict, action: str) -> dict:
    """
    Simulates performing the action (prints an agent-activity-style line)
    and writes a structured record to the audit log. Returns the record
    in case the caller (graph.py) wants to collect them for a summary.
    """
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "site_id": site["id"],
        "site_name": site["name"],
        "risk_score": risk_result["risk_score"],
        "risk_level": risk_result["risk_level"],
        "breakdown": risk_result["breakdown"],
        "action_taken": action,
    }

    # Agent-activity-timeline style console output for the demo
    print(f"{_timestamp()}  {site['name']}")
    print(
        f"{_timestamp()}  → Risk classified: {risk_result['risk_level']} "
        f"(score {risk_result['risk_score']})"
    )
    print(f"{_timestamp()}  → Action: {action}")
    print()

    with open(AUDIT_LOG_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")

    return record


if __name__ == "__main__":
    # No network needed - exercises the full decide -> execute -> log
    # path against a fabricated risk result.

    fake_site = {"id": "site_01", "name": "Phoenix Warehouse District"}
    fake_risk_result = {
        "risk_score": 85.5,
        "risk_level": "CRITICAL",
        "breakdown": {
            "temperature_score": 18.7,
            "exceedance_score": 22.5,
            "persistence_score": 19.4,
            "schedule_overlap_score": 25.0,
        },
    }

    action = decide_action(fake_risk_result["risk_level"])
    assert action == "reschedule_outdoor_work_and_notify_supervisor"

    record = execute_action(fake_site, fake_risk_result, action)
    print("Logged record:", record)
    print("\nCheck audit_log.jsonl - it should now have one line in it.")
