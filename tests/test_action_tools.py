"""
Tests for tools/action_tools.py - decision policy and action execution.
Run with: pytest tests/test_action_tools.py -v

Email sending is NOT tested here on purpose - tests shouldn't send real
emails every time they run. ENABLE_EMAIL_ALERTS is forced off for these
tests regardless of what .env says.
"""

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Force email off before importing, so no test run ever sends a real email
os.environ["ENABLE_EMAIL_ALERTS"] = "false"

import tools.action_tools as action_tools
import pytest


@pytest.fixture(autouse=True)
def redirect_audit_log(tmp_path, monkeypatch):
    """Every test in this file writes to a temp log, never the real one."""
    temp_log = tmp_path / "test_audit_log.jsonl"
    monkeypatch.setattr(action_tools, "AUDIT_LOG_PATH", str(temp_log))


from tools.action_tools import decide_action, execute_action


def test_decide_action_low():
    assert decide_action("LOW") == "no_action_required"


def test_decide_action_moderate():
    assert decide_action("MODERATE") == "monitor_conditions"


def test_decide_action_high():
    assert decide_action("HIGH") == "notify_supervisor"


def test_decide_action_critical():
    assert decide_action("CRITICAL") == "reschedule_outdoor_work_and_notify_supervisor"


def test_decide_action_unknown_level_defaults_safe():
    """
    If risk_engine ever returned something unexpected, action policy
    should default to a safe no-op, not crash or guess.
    """
    assert decide_action("SOMETHING_UNEXPECTED") == "no_action_required"


def test_execute_action_writes_to_log(tmp_path, monkeypatch):
    """
    Redirects the audit log to a temp file so this test doesn't pollute
    the real audit_log.jsonl.
    """
    temp_log = tmp_path / "test_audit_log.jsonl"
    monkeypatch.setattr(action_tools, "AUDIT_LOG_PATH", str(temp_log))

    site = {"id": "test_site", "name": "Test Site"}
    risk_result = {
        "risk_score": 85.5,
        "risk_level": "CRITICAL",
        "breakdown": {
            "temperature_score": 20.0,
            "exceedance_score": 25.0,
            "persistence_score": 20.5,
            "schedule_overlap_score": 20.0,
        },
    }

    record = execute_action(
        site, risk_result, "reschedule_outdoor_work_and_notify_supervisor"
    )

    assert temp_log.exists()
    lines = temp_log.read_text().strip().split("\n")
    assert len(lines) == 1

    logged = json.loads(lines[0])
    assert logged["site_id"] == "test_site"
    assert logged["risk_level"] == "CRITICAL"
    assert logged["action_taken"] == "reschedule_outdoor_work_and_notify_supervisor"


def test_execute_action_no_email_when_alerts_disabled():
    """
    With ENABLE_EMAIL_ALERTS forced off, even a CRITICAL site should
    report email_alert_sent=False, and should not raise any error.
    """
    site = {"id": "test_site_2", "name": "Test Site 2"}
    risk_result = {
        "risk_score": 95.0,
        "risk_level": "CRITICAL",
        "breakdown": {
            "temperature_score": 25.0,
            "exceedance_score": 25.0,
            "persistence_score": 25.0,
            "schedule_overlap_score": 20.0,
        },
    }
    record = execute_action(
        site, risk_result, "reschedule_outdoor_work_and_notify_supervisor"
    )
    assert record["email_alert_sent"] is False


def test_execute_action_low_risk_never_attempts_email():
    site = {"id": "test_site_3", "name": "Test Site 3"}
    risk_result = {
        "risk_score": 25.0,
        "risk_level": "LOW",
        "breakdown": {
            "temperature_score": 0.0,
            "exceedance_score": 0.0,
            "persistence_score": 0.0,
            "schedule_overlap_score": 25.0,
        },
    }
    record = execute_action(site, risk_result, "no_action_required")
    assert record["email_alert_sent"] is False
    assert record["action_taken"] == "no_action_required"


def test_execute_action_includes_evidence_when_provided():
    site = {"id": "test_site_4", "name": "Test Site 4"}
    risk_result = {
        "risk_score": 43.3,
        "risk_level": "MODERATE",
        "breakdown": {
            "temperature_score": 18.3,
            "exceedance_score": 0.0,
            "persistence_score": 0.0,
            "schedule_overlap_score": 25.0,
        },
    }
    evidence = {
        "temperature_c": 36.0,
        "exceedance_hours": 0.0,
        "persistence_hours": 0.0,
        "peak_hour": 14,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    record = execute_action(site, risk_result, "monitor_conditions", evidence=evidence)
    assert record["evidence"]["temperature_c"] == 36.0
    assert record["evidence"]["peak_hour"] == 14
