"""
LangGraph pipeline: investigate -> assess risk -> decide -> act, run once
per site. Sites loop happens outside the graph (simplest and most
debuggable), the graph itself handles one site per invocation.

MOCK_MODE=true (default) uses fabricated data shaped exactly like the
real FortyGuard responses, so the whole pipeline runs and is verifiable
tonight, with zero API key. Flip MOCK_MODE to false once the key is
live and confirmed working - nothing else in this file needs to change,
since the mock and live functions have identical signatures/return shapes.
"""

import json
import os
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.graph import StateGraph, END

from risk_engine import calculate_operational_risk
from tools.action_tools import decide_action, execute_action

load_dotenv()

MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"
STUDY_DATE = "2026-07-15"  # any date in range; used for the demo run

# ---------------------------------------------------------------------
# Mock data source - fabricated, but shaped exactly like a real parsed
# response from tools/fortyguard_tools.py. Hand-picked to give the risk
# engine a real spread across LOW/MODERATE/HIGH/CRITICAL for the demo.
# ---------------------------------------------------------------------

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


def mock_get_conditions(site: dict) -> dict:
    data = MOCK_CONDITIONS[site["id"]]
    return {
        "temperature_c": data["temperature_c"],
        "peak_hour": data["peak_hour"],
        "humidity_percent": data["humidity_percent"],
    }


def mock_get_exceedance(site: dict) -> float:
    return MOCK_CONDITIONS[site["id"]]["exceedance_hours"]


def mock_get_persistence(site: dict) -> float:
    return MOCK_CONDITIONS[site["id"]]["persistence_hours"]


# ---------------------------------------------------------------------
# Graph state and nodes
# ---------------------------------------------------------------------


class SiteState(TypedDict, total=False):
    site: dict
    temperature_c: float
    peak_hour: int
    humidity_percent: float
    exceedance_hours: float
    persistence_hours: float
    risk_result: dict
    action: str
    record: dict


def investigate_environmental(state: SiteState) -> SiteState:
    site = state["site"]
    if MOCK_MODE:
        conditions = mock_get_conditions(site)
    else:
        from tools.fortyguard_tools import get_environmental_conditions

        conditions = get_environmental_conditions(site, STUDY_DATE)
    return {**state, **conditions}


def investigate_exceedance(state: SiteState) -> SiteState:
    site = state["site"]
    if MOCK_MODE:
        hours = mock_get_exceedance(site)
    else:
        from tools.fortyguard_tools import get_exceedance_hours

        hours = get_exceedance_hours(site, STUDY_DATE)
    return {**state, "exceedance_hours": hours}


def investigate_persistence(state: SiteState) -> SiteState:
    site = state["site"]
    if MOCK_MODE:
        hours = mock_get_persistence(site)
    else:
        from tools.fortyguard_tools import get_persistence_hours

        hours = get_persistence_hours(site, STUDY_DATE)
    return {**state, "persistence_hours": hours}


def assess_risk(state: SiteState) -> SiteState:
    site = state["site"]
    evidence = {
        "temperature_c": state["temperature_c"],
        "exceedance_hours": state["exceedance_hours"],
        "persistence_hours": state["persistence_hours"],
        "peak_hour": state["peak_hour"],
        "operating_hours": site["operating_hours"],
    }
    return {**state, "risk_result": calculate_operational_risk(evidence)}


def decide_and_act(state: SiteState) -> SiteState:
    action = decide_action(state["risk_result"]["risk_level"])
    record = execute_action(state["site"], state["risk_result"], action)
    return {**state, "action": action, "record": record}


def build_graph():
    graph = StateGraph(SiteState)
    graph.add_node("investigate_environmental", investigate_environmental)
    graph.add_node("investigate_exceedance", investigate_exceedance)
    graph.add_node("investigate_persistence", investigate_persistence)
    graph.add_node("assess_risk", assess_risk)
    graph.add_node("decide_and_act", decide_and_act)

    graph.set_entry_point("investigate_environmental")
    graph.add_edge("investigate_environmental", "investigate_exceedance")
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

    print(
        f"HeatOps Autopilot — running {'MOCK' if MOCK_MODE else 'LIVE'} analysis "
        f"on {len(sites)} sites\n"
    )

    for site in sites:
        final_state = compiled_graph.invoke({"site": site})
        results.append(final_state["record"])

    summary = {}
    for r in results:
        summary[r["risk_level"]] = summary.get(r["risk_level"], 0) + 1

    print("Run complete. Risk level summary:", summary)
    return results


if __name__ == "__main__":
    run_all_sites()
