"""
Wraps the three FortyGuard calls the risk engine actually needs:
  - peak-hour temperature (from environmental_parameters)
  - exceedance hours (from create_heatmap, analytic_type='exceedance')
  - persistence hours (from create_heatmap, analytic_type='persistence')

Design note: exceedance/persistence are heatmap (polygon-AOI) concepts,
not point concepts, so each site gets a small box built around its
lat/lon. Kept tiny on purpose so it resolves to ~1 tile instead of a
whole neighbourhood - we want "conditions at this site", not a district
average.

Everything that touches the network lives in the *_live functions.
Everything above that (parsing) is pulled into its own functions so it
can be tested right now, without an API key, using fabricated
responses shaped like the real documented schema.
"""

import os
import json
import hashlib
from dotenv import load_dotenv

load_dotenv()

SITE_BOX_BUFFER_DEG = 0.0015  # ~1km box around the point
DEFAULT_GRANULARITY = 100  # coarsest/cheapest tile size
DEFAULT_THRESHOLD_C = 35.0  # matches risk_engine's danger anchor

CACHE_DIR = "data/cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def _cache_key(prefix: str, site: dict, date: str) -> str:
    raw = f"{prefix}:{site['id']}:{date}"
    return hashlib.md5(raw.encode()).hexdigest()


def _cache_get(prefix: str, site: dict, date: str):
    path = os.path.join(CACHE_DIR, _cache_key(prefix, site, date) + ".json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def _cache_set(prefix: str, site: dict, date: str, value):
    path = os.path.join(CACHE_DIR, _cache_key(prefix, site, date) + ".json")
    with open(path, "w") as f:
        json.dump(value, f)


def build_point_aoi(
    latitude: float, longitude: float, buffer_deg: float = SITE_BOX_BUFFER_DEG
) -> dict:
    """Small square polygon AOI centered on a site's lat/lon."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [longitude - buffer_deg, latitude - buffer_deg],
                            [longitude + buffer_deg, latitude - buffer_deg],
                            [longitude + buffer_deg, latitude + buffer_deg],
                            [longitude - buffer_deg, latitude + buffer_deg],
                            [longitude - buffer_deg, latitude - buffer_deg],
                        ]
                    ],
                },
            }
        ],
    }


# ---------------------------------------------------------------------
# Parsing functions - pure, testable right now without any network call
# ---------------------------------------------------------------------


def extract_peak_conditions(env_params_result: dict) -> dict:
    """
    Same as before, but now also keeps the full 24-hour curve so the
    dashboard can chart it, not just report the single peak value.
    """
    location = env_params_result["locations"][0]
    params = location["parameters"]
    apparent_temps = params["apparent_temperature_celsius"]
    humidity = params.get("relative_humidity_percent", [None] * len(apparent_temps))

    peak_hour = max(range(len(apparent_temps)), key=lambda h: apparent_temps[h])

    return {
        "temperature_c": apparent_temps[peak_hour],
        "peak_hour": peak_hour,
        "humidity_percent": humidity[peak_hour],
        "hourly_temperatures": apparent_temps,
    }


def extract_heatmap_stat(heatmap_result: dict) -> float:
    """
    heatmap_result is the 'result' dict from client.create_heatmap() with
    analytic_type='exceedance' or 'persistence'. Returns the AOI-wide mean.

    If the AOI happened to land on zero matching tiles, 'mean' won't be
    present - treat that as 0.0 (no exceedance/persistence signal) rather
    than crashing the whole pipeline over one edge-case site.
    """
    stats = heatmap_result["stats_data"]
    if "mean" in stats:
        return stats["mean"]
    n_cells = stats.get("n_cells", 0)
    print(f"    ⚠ No data for this AOI (n_cells={n_cells}) - treating as 0.0")
    return 0.0


# ---------------------------------------------------------------------
# Live functions - need FORTYGUARD_API_KEY, tested once the key arrives
# ---------------------------------------------------------------------


def get_environmental_conditions(site: dict, date: str) -> dict:
    cached = _cache_get("env", site, date)
    if cached is not None:
        print(f"    (cached) using saved real result for {site['name']}")
        return cached

    from fortyguard import FortyGuardClient

    client = FortyGuardClient()

    response = client.environmental_parameters(
        latitude=site["latitude"],
        longitude=site["longitude"],
        temperature=30.0,
        start_date=date,
        filter_type=3,
    )
    result = extract_peak_conditions(response["result"])
    _cache_set("env", site, date, result)
    return result


def get_exceedance_hours(
    site: dict, date: str, threshold_c: float = DEFAULT_THRESHOLD_C
) -> float:
    cached = _cache_get("exceedance", site, date)
    if cached is not None:
        print(f"    (cached) using saved real result for {site['name']}")
        return cached

    from fortyguard import FortyGuardClient

    client = FortyGuardClient()

    response = client.create_heatmap(
        polygon_aoi=build_point_aoi(site["latitude"], site["longitude"]),
        start_date=date,
        start_time="00:00",
        end_time="23:00",
        filter_type=2,
        analytic_type="exceedance",
        threshold=threshold_c,
        direction="above",
        granularity=DEFAULT_GRANULARITY,
    )
    result = extract_heatmap_stat(response["result"])
    _cache_set("exceedance", site, date, result)
    return result


def get_persistence_hours(
    site: dict, date: str, threshold_c: float = DEFAULT_THRESHOLD_C
) -> float:
    cached = _cache_get("persistence", site, date)
    if cached is not None:
        print(f"    (cached) using saved real result for {site['name']}")
        return cached

    from fortyguard import FortyGuardClient

    client = FortyGuardClient()

    response = client.create_heatmap(
        polygon_aoi=build_point_aoi(site["latitude"], site["longitude"]),
        start_date=date,
        start_time="00:00",
        end_time="23:00",
        filter_type=2,
        analytic_type="persistence",
        threshold=threshold_c,
        direction="above",
        granularity=DEFAULT_GRANULARITY,
    )
    result = extract_heatmap_stat(response["result"])
    _cache_set("persistence", site, date, result)
    return result


if __name__ == "__main__":
    # No API key needed for this block - fabricated responses shaped like
    # the real documented schema, just to prove the parsing logic works.

    fake_env_params_result = {
        "locations": [
            {
                "lat": 33.4484,
                "lon": -112.0740,
                "parameters": {
                    "apparent_temperature_celsius": [22.1, 21.0, 20.5]
                    + [24.0] * 10
                    + [41.2]
                    + [38.0] * 10,
                    "relative_humidity_percent": [40] * 24,
                },
            }
        ]
    }
    peak = extract_peak_conditions(fake_env_params_result)
    print("Parsed peak conditions:", peak)
    assert peak["temperature_c"] == 41.2
    assert peak["peak_hour"] == 13

    fake_heatmap_result = {
        "stats_data": {
            "activity_id": "test",
            "analytic_type": "exceedance",
            "units": "hour",
            "n_cells": 1,
            "min": 5.4,
            "max": 5.4,
            "mean": 5.4,
        }
    }
    stat = extract_heatmap_stat(fake_heatmap_result)
    print("Parsed heatmap stat:", stat)
    assert stat == 5.4

    print(
        "\nParsing logic verified against mock data. Live calls need FORTYGUARD_API_KEY."
    )
