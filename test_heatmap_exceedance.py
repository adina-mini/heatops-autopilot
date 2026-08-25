"""One-time check: real create_heatmap call (exceedance) against one
site's small AOI box, run through our actual parsing function."""

from dotenv import load_dotenv

load_dotenv()

import json
from fortyguard import FortyGuardClient
from tools.fortyguard_tools import build_point_aoi, extract_heatmap_stat

client = FortyGuardClient()

aoi = build_point_aoi(latitude=33.4484, longitude=-112.0740)

response = client.create_heatmap(
    polygon_aoi=aoi,
    start_date="2026-08-15",
    start_time="00:00",
    end_time="23:00",
    filter_type=2,  # range of hours, same day
    analytic_type="exceedance",
    threshold=35.0,
    direction="above",
    granularity=100,
)

print("Raw stats_data:")
print(json.dumps(response["result"]["stats_data"], indent=2))

print("\n--- Trying our parsing function ---")
parsed = extract_heatmap_stat(response["result"])
print("Exceedance hours:", parsed)
