"""
LangGraph pipeline: screen -> (skip or investigate) -> assess risk -> decide -> act.

Screening: cheap environmental_parameters call gives peak apparent
temperature. If it sits safely below the danger threshold (7C buffer,
since env_params and the heatmap endpoint are different data layers
that can disagree slightly), skip the two expensive heatmap calls.

STUDY_DATE is dynamic - always "today" at run time, so every fresh run
pulls genuinely current conditions rather than a fixed historical date.

MOCK_MODE=true uses fabricated data. MOCK_MODE=false calls the real API.
"""

import json
import math
import os
from datetime import date
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.graph import StateGraph, END

from risk_engine import calculate_operational_risk
from tools.action_tools import decide_action, execute_action

load_dotenv()

MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"
from datetime import timedelta

STUDY_DATE = (
    date.today() - timedelta(days=1)
).isoformat()  # yesterday - safely never "future" to FortyGuard's backend, still current
DANGER_THRESHOLD_C = 35.0
SCREENING_MARGIN_C = 7.0
SCREENING_SAFE_CUTOFF_C = DANGER_THRESHOLD_C - SCREENING_MARGIN_C  # 28.0

MOCK_CONDITIONS = {
    "site_01": {
        "temperature_c": 42.0,
        "peak_hour": 14,
        "humidity_percent": 15,
        "exceedance_hours": 6.0,
        "persistence_hours": 4.0,
    },
    "site_02": {
        "temperature_c": 40.5,
        "peak_hour": 13,
        "humidity_percent": 20,
        "exceedance_hours": 5.0,
        "persistence_hours": 3.0,
    },
    "site_03": {
        "temperature_c": 39.0,
        "peak_hour": 13,
        "humidity_percent": 25,
        "exceedance_hours": 4.0,
        "persistence_hours": 2.5,
    },
    "site_04": {
        "temperature_c": 36.0,
        "peak_hour": 14,
        "humidity_percent": 55,
        "exceedance_hours": 2.5,
        "persistence_hours": 1.5,
    },
    "site_05": {
        "temperature_c": 24.0,
        "peak_hour": 15,
        "humidity_percent": 50,
        "exceedance_hours": 0.0,
        "persistence_hours": 0.0,
    },
    "site_06": {
        "temperature_c": 26.0,
        "peak_hour": 15,
        "humidity_percent": 45,
        "exceedance_hours": 0.5,
        "persistence_hours": 0.3,
    },
    "site_07": {
        "temperature_c": 31.0,
        "peak_hour": 14,
        "humidity_percent": 20,
        "exceedance_hours": 1.0,
        "persistence_hours": 0.5,
    },
    "site_08": {
        "temperature_c": 29.0,
        "peak_hour": 14,
        "humidity_percent": 40,
        "exceedance_hours": 0.5,
        "persistence_hours": 0.2,
    },
}


def _synthetic_daily_curve(peak_temp, peak_hour, swing=14.0):
    trough = peak_temp - swing
    curve = []
    for h in range(24):
        angle = (h - peak_hour) / 24 * 2 * math.pi
        val = trough + (peak_temp - trough) * (0.5 * (1 + math.cos(angle)))
        curve.append(round(val, 1))
    return curve


def mock_get_conditions(site):
    d = MOCK_CONDITIONS[site["id"]]
    return {
        "temperature_c": d["temperature_c"],
        "peak_hour": d["peak_hour"],
        "humidity_percent": d["humidity_percent"],
        "hourly_temperatures": _synthetic_daily_curve(
            d["temperature_c"], d["peak_hour"]
        ),
    }


def mock_get_exceedance(site):
    return MOCK_CONDITIONS[site["id"]]["exceedance_hours"]


def mock_get_persistence(site):
    return MOCK_CONDITIONS[site["id"]]["persistence_hours"]


class SiteState(TypedDict, total=False):
    site: dict
    temperature_c: float
    peak_hour: int
    humidity_percent: float
    hourly_temperatures: list
    exceedance_hours: float
    persistence_hours: float
    screened_out: bool
    risk_result: dict
    action: str
    record: dict


def screen_site(state):
    site = state["site"]
    if MOCK_MODE:
        conditions = mock_get_conditions(site)
    else:
        from tools.fortyguard_tools import get_environmental_conditions

        conditions = get_environmental_conditions(site, STUDY_DATE)
    screened_out = conditions["temperature_c"] < SCREENING_SAFE_CUTOFF_C
    return {**state, **conditions, "screened_out": screened_out}


def route_after_screening(state):
    return "assess_risk" if state["screened_out"] else "investigate_exceedance"


def investigate_exceedance(state):
    site = state["site"]
    if MOCK_MODE:
        hours = mock_get_exceedance(site)
    else:
        from tools.fortyguard_tools import get_exceedance_hours

        hours = get_exceedance_hours(site, STUDY_DATE)
    return {**state, "exceedance_hours": hours}


def investigate_persistence(state):
    site = state["site"]
    if MOCK_MODE:
        hours = mock_get_persistence(site)
    else:
        from tools.fortyguard_tools import get_persistence_hours

        hours = get_persistence_hours(site, STUDY_DATE)
    return {**state, "persistence_hours": hours}


def assess_risk(state):
    site = state["site"]
    if state.get("screened_out"):
        print(
            f"  → Screened as low-risk (peak {state['temperature_c']}°C < {SCREENING_SAFE_CUTOFF_C}°C cutoff) — skipping deep investigation"
        )
        exceedance_hours = 0.0
        persistence_hours = 0.0
    else:
        exceedance_hours = state["exceedance_hours"]
        persistence_hours = state["persistence_hours"]

    evidence = {
        "temperature_c": state["temperature_c"],
        "exceedance_hours": exceedance_hours,
        "persistence_hours": persistence_hours,
        "peak_hour": state["peak_hour"],
        "operating_hours": site["operating_hours"],
    }
    return {
        **state,
        "exceedance_hours": exceedance_hours,
        "persistence_hours": persistence_hours,
        "risk_result": calculate_operational_risk(evidence),
    }


def decide_and_act(state):
    site = state["site"]
    action = decide_action(state["risk_result"]["risk_level"])

    evidence_for_log = {
        "temperature_c": state["temperature_c"],
        "exceedance_hours": state["exceedance_hours"],
        "persistence_hours": state["persistence_hours"],
        "peak_hour": state["peak_hour"],
        "operating_hours": site["operating_hours"],
        "investigation_skipped": state.get("screened_out", False),
    }

    record = execute_action(
        site,
        state["risk_result"],
        action,
        hourly_temperatures=state.get("hourly_temperatures", []),
        evidence=evidence_for_log,
    )
    record["investigation_skipped"] = state.get("screened_out", False)
    return {**state, "action": action, "record": record}


def build_graph():
    graph = StateGraph(SiteState)
    graph.add_node("screen_site", screen_site)
    graph.add_node("investigate_exceedance", investigate_exceedance)
    graph.add_node("investigate_persistence", investigate_persistence)
    graph.add_node("assess_risk", assess_risk)
    graph.add_node("decide_and_act", decide_and_act)

    graph.set_entry_point("screen_site")
    graph.add_conditional_edges(
        "screen_site",
        route_after_screening,
        {
            "assess_risk": "assess_risk",
            "investigate_exceedance": "investigate_exceedance",
        },
    )
    graph.add_edge("investigate_exceedance", "investigate_persistence")
    graph.add_edge("investigate_persistence", "assess_risk")
    graph.add_edge("assess_risk", "decide_and_act")
    graph.add_edge("decide_and_act", END)

    return graph.compile()


def run_all_sites():
    with open("data/sites.json") as f:
        sites = json.load(f)

    compiled_graph = build_graph()
    results = []
    skipped_count = 0

    print(
        f"HeatOps Autopilot — running {'MOCK' if MOCK_MODE else 'LIVE'} analysis on {len(sites)} sites for {STUDY_DATE}\n"
    )

    for site in sites:
        try:
            final_state = compiled_graph.invoke({"site": site})
            results.append(final_state["record"])
            if final_state.get("screened_out"):
                skipped_count += 1
        except Exception as e:
            print(
                f"⚠ Site {site['name']} failed: {e} — skipping, continuing with remaining sites\n"
            )

    summary = {}
    for r in results:
        summary[r["risk_level"]] = summary.get(r["risk_level"], 0) + 1

    print(f"Run complete. Risk level summary: {summary}")
    print(
        f"Sites screened out (skipped deep investigation): {skipped_count}/{len(sites)}"
    )
    print(f"Sites that failed: {len(sites) - len(results)}")
    return results


if __name__ == "__main__":
    run_all_sites()
