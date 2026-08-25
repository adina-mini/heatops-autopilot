"""
Deterministic heat-risk scoring engine for HeatOps Autopilot.

No LLM involved here on purpose — this is pure arithmetic so the
risk classification is explainable and defensible, not "the AI felt
like it was dangerous." The agent's decision layer (later, in
graph.py) uses this score as evidence, it doesn't invent it.

Score breakdown (each component maxes at 25, total 0-100):
    temperature_score      - how hot, in absolute terms
    exceedance_score        - hours spent above the danger threshold
    persistence_score       - longest continuous dangerous stretch
    schedule_overlap_score  - does the danger window hit working hours

These weights/thresholds are OUR product policy, not an official
FortyGuard or medical standard - make them configurable so a real
org could tune them to their own risk tolerance.
"""

DEFAULT_POLICY = {
    "temperature_min_c": 30.0,  # below this -> 0 temperature points
    "temperature_max_c": 45.0,  # at/above this -> full temperature points
    "exceedance_max_hours": 6.0,  # hours above threshold that maxes out the score
    "persistence_max_hours": 4.0,  # longest continuous run that maxes out the score
    "risk_thresholds": {
        "LOW": (0, 29),
        "MODERATE": (30, 59),
        "HIGH": (60, 79),
        "CRITICAL": (80, 100),
    },
}


def _clamp(value: float, lo: float = 0.0, hi: float = 25.0) -> float:
    return max(lo, min(hi, value))


def score_temperature(temp_c: float, policy: dict = DEFAULT_POLICY) -> float:
    lo, hi = policy["temperature_min_c"], policy["temperature_max_c"]
    if hi == lo:
        return 0.0
    fraction = (temp_c - lo) / (hi - lo)
    return _clamp(fraction * 25)


def score_exceedance(exceedance_hours: float, policy: dict = DEFAULT_POLICY) -> float:
    cap = policy["exceedance_max_hours"]
    if cap <= 0:
        return 0.0
    return _clamp((exceedance_hours / cap) * 25)


def score_persistence(persistence_hours: float, policy: dict = DEFAULT_POLICY) -> float:
    cap = policy["persistence_max_hours"]
    if cap <= 0:
        return 0.0
    return _clamp((persistence_hours / cap) * 25)


def score_schedule_overlap(peak_hour: int, operating_hours: dict) -> float:
    """
    peak_hour: integer hour (0-23) when conditions are worst.
    operating_hours: {"start": "08:00", "end": "18:00"}
    Full 25 points if the peak falls inside operating hours, else 0.
    """
    start_hour = int(operating_hours["start"].split(":")[0])
    end_hour = int(operating_hours["end"].split(":")[0])
    return 25.0 if start_hour <= peak_hour < end_hour else 0.0


def classify(score: float, policy: dict = DEFAULT_POLICY) -> str:
    levels_by_lower_bound = sorted(
        policy["risk_thresholds"].items(), key=lambda kv: kv[1][0], reverse=True
    )
    for level, (lo, _hi) in levels_by_lower_bound:
        if score >= lo:
            return level
    return "LOW"


def calculate_operational_risk(evidence: dict, policy: dict = DEFAULT_POLICY) -> dict:
    """
    evidence expected shape:
        {
            "temperature_c": float,
            "exceedance_hours": float,
            "persistence_hours": float,
            "peak_hour": int,              # 0-23
            "operating_hours": {"start": "08:00", "end": "18:00"},
        }
    Returns the full breakdown so it can be logged/audited, not just
    the final label.
    """
    t = score_temperature(evidence["temperature_c"], policy)
    e = score_exceedance(evidence["exceedance_hours"], policy)
    p = score_persistence(evidence["persistence_hours"], policy)
    s = score_schedule_overlap(evidence["peak_hour"], evidence["operating_hours"])

    total = round(t + e + p + s, 1)
    level = classify(total, policy)

    return {
        "risk_score": total,
        "risk_level": level,
        "breakdown": {
            "temperature_score": round(t, 1),
            "exceedance_score": round(e, 1),
            "persistence_score": round(p, 1),
            "schedule_overlap_score": round(s, 1),
        },
    }


if __name__ == "__main__":
    # Hand-verified test cases - run `python risk_engine.py` to check
    # the engine agrees with what a human would call obviously right.

    critical_site = {
        "temperature_c": 41.2,
        "exceedance_hours": 5.4,
        "persistence_hours": 3.1,
        "peak_hour": 14,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(critical_site)
    print("CRITICAL test site:", result)
    assert (
        result["risk_level"] == "CRITICAL"
    ), "Expected CRITICAL for the hot/long-exposure site"

    mild_site = {
        "temperature_c": 22.0,
        "exceedance_hours": 0.0,
        "persistence_hours": 0.0,
        "peak_hour": 15,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(mild_site)
    print("LOW test site:", result)
    assert result["risk_level"] == "LOW", "Expected LOW for the mild site"

    moderate_site = {
        "temperature_c": 38.0,
        "exceedance_hours": 2.0,
        "persistence_hours": 1.0,
        "peak_hour": 13,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(moderate_site)
    print("MODERATE test site:", result)
    assert (
        result["risk_level"] == "MODERATE"
    ), "Expected MODERATE for the mid-range site"

    print("\nAll test cases passed.")
