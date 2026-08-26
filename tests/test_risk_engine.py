"""
Tests for risk_engine.py - the deterministic scoring engine.
Run with: pytest tests/test_risk_engine.py -v
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from risk_engine import (
    score_temperature,
    score_exceedance,
    score_persistence,
    score_schedule_overlap,
    classify,
    calculate_operational_risk,
)


def test_temperature_score_below_min_is_zero():
    assert score_temperature(25.0) == 0.0


def test_temperature_score_at_max_is_full():
    assert score_temperature(45.0) == 25.0


def test_temperature_score_above_max_is_capped():
    assert score_temperature(60.0) == 25.0


def test_exceedance_score_zero_hours():
    assert score_exceedance(0.0) == 0.0


def test_exceedance_score_at_cap():
    assert score_exceedance(6.0) == 25.0


def test_exceedance_score_beyond_cap_is_capped():
    assert score_exceedance(20.0) == 25.0


def test_persistence_score_at_cap():
    assert score_persistence(4.0) == 25.0


def test_schedule_overlap_during_hours():
    hours = {"start": "08:00", "end": "18:00"}
    assert score_schedule_overlap(14, hours) == 25.0


def test_schedule_overlap_outside_hours():
    hours = {"start": "08:00", "end": "18:00"}
    assert score_schedule_overlap(3, hours) == 0.0


def test_schedule_overlap_at_boundary_start_is_included():
    hours = {"start": "08:00", "end": "18:00"}
    assert score_schedule_overlap(8, hours) == 25.0


def test_schedule_overlap_at_boundary_end_is_excluded():
    hours = {"start": "08:00", "end": "18:00"}
    assert score_schedule_overlap(18, hours) == 0.0


def test_classify_low_at_zero():
    assert classify(0.0) == "LOW"


def test_classify_low_just_below_moderate():
    assert classify(29.9) == "LOW"


def test_classify_moderate_at_boundary():
    assert classify(30.0) == "MODERATE"


def test_classify_moderate_just_below_high():
    assert classify(59.9) == "MODERATE"


def test_classify_high_at_boundary():
    assert classify(60.0) == "HIGH"


def test_classify_the_original_bug_case():
    """
    This is the exact score that used to fall through the gap between
    integer band boundaries and return UNKNOWN. Confirms the fix holds.
    """
    assert classify(79.7) == "HIGH"


def test_classify_critical_at_boundary():
    assert classify(80.0) == "CRITICAL"


def test_classify_critical_at_max():
    assert classify(100.0) == "CRITICAL"


def test_calculate_operational_risk_critical_site():
    """
    The Site #17 example from the original project brief - hot,
    long exceedance, long persistence, during work hours.
    """
    evidence = {
        "temperature_c": 41.2,
        "exceedance_hours": 5.4,
        "persistence_hours": 3.1,
        "peak_hour": 14,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(evidence)
    assert result["risk_level"] == "CRITICAL"
    assert result["risk_score"] > 80


def test_calculate_operational_risk_low_site():
    evidence = {
        "temperature_c": 22.0,
        "exceedance_hours": 0.0,
        "persistence_hours": 0.0,
        "peak_hour": 15,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(evidence)
    assert result["risk_level"] == "LOW"


def test_calculate_operational_risk_returns_breakdown():
    evidence = {
        "temperature_c": 38.0,
        "exceedance_hours": 2.0,
        "persistence_hours": 1.0,
        "peak_hour": 13,
        "operating_hours": {"start": "08:00", "end": "18:00"},
    }
    result = calculate_operational_risk(evidence)
    assert "breakdown" in result
    assert set(result["breakdown"].keys()) == {
        "temperature_score",
        "exceedance_score",
        "persistence_score",
        "schedule_overlap_score",
    }
