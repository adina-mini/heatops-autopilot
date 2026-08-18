"""
Turns a risk classification into a decided action, then executes and
logs it. Logging is always real. Email alerting is real too, gated
behind ENABLE_EMAIL_ALERTS so you can test the pipeline without
spamming an inbox on every run.
"""

import json
import os
import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv()

AUDIT_LOG_PATH = "audit_log.jsonl"

ACTION_POLICY = {
    "LOW": "no_action_required",
    "MODERATE": "monitor_conditions",
    "HIGH": "notify_supervisor",
    "CRITICAL": "reschedule_outdoor_work_and_notify_supervisor",
}

ALERT_LEVELS = {"HIGH", "CRITICAL"}  # only these trigger a real email

EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD")
ALERT_RECIPIENT_EMAIL = os.getenv("ALERT_RECIPIENT_EMAIL")
ENABLE_EMAIL_ALERTS = os.getenv("ENABLE_EMAIL_ALERTS", "false").lower() == "true"


def decide_action(risk_level: str) -> str:
    return ACTION_POLICY.get(risk_level, "no_action_required")


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def send_email_alert(site: dict, risk_result: dict, action: str) -> bool:
    """
    Real email via Gmail SMTP. Returns True/False so callers can log
    whether it actually sent - never raises, so a network hiccup can't
    take down the whole agent run.
    """
    if not ENABLE_EMAIL_ALERTS:
        return False
    if not (EMAIL_ADDRESS and EMAIL_APP_PASSWORD and ALERT_RECIPIENT_EMAIL):
        print(f"{_timestamp()}  ⚠ Email alert skipped - missing EMAIL_* vars in .env")
        return False

    subject = f"[HeatOps Autopilot] {risk_result['risk_level']} risk — {site['name']}"
    body = (
        f"Site: {site['name']}\n"
        f"Risk level: {risk_result['risk_level']} (score {risk_result['risk_score']}/100)\n\n"
        f"Breakdown:\n"
        f"  Temperature score:   {risk_result['breakdown']['temperature_score']}\n"
        f"  Exceedance score:    {risk_result['breakdown']['exceedance_score']}\n"
        f"  Persistence score:   {risk_result['breakdown']['persistence_score']}\n"
        f"  Schedule overlap:    {risk_result['breakdown']['schedule_overlap_score']}\n\n"
        f"Recommended action: {action.replace('_', ' ')}\n\n"
        f"— Sent automatically by HeatOps Autopilot"
    )

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = ALERT_RECIPIENT_EMAIL

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
            server.send_message(msg)
        print(f"{_timestamp()}  → Email alert sent to {ALERT_RECIPIENT_EMAIL}")
        return True
    except Exception as e:
        print(f"{_timestamp()}  ⚠ Email alert failed: {e}")
        return False


def execute_action(site: dict, risk_result: dict, action: str) -> dict:
    email_sent = False
    if risk_result["risk_level"] in ALERT_LEVELS:
        email_sent = send_email_alert(site, risk_result, action)

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "site_id": site["id"],
        "site_name": site["name"],
        "risk_score": risk_result["risk_score"],
        "risk_level": risk_result["risk_level"],
        "breakdown": risk_result["breakdown"],
        "action_taken": action,
        "email_alert_sent": email_sent,
    }

    print(f"{_timestamp()}  {site['name']}")
    print(f"{_timestamp()}  → Risk classified: {risk_result['risk_level']} "
          f"(score {risk_result['risk_score']})")
    print(f"{_timestamp()}  → Action: {action}")
    print()

    with open(AUDIT_LOG_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")

    return record


if __name__ == "__main__":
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
    record = execute_action(fake_site, fake_risk_result, action)
    print("Logged record:", record)