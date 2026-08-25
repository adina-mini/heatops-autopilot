"""One-time check: real environmental_parameters call against one site,
run through our actual parsing function. Delete once confirmed."""

from dotenv import load_dotenv

load_dotenv()

import json
from fortyguard import FortyGuardClient
from tools.fortyguard_tools import extract_peak_conditions

client = FortyGuardClient()

response = client.environmental_parameters(
    latitude=33.4484,
    longitude=-112.0740,
    temperature=30.0,  # required anchor value
    start_date="2026-08-15",
    filter_type=3,  # single day, full 24h series
)

print("Raw result keys:", list(response["result"].keys()))
print("\nFull raw result:")
print(
    json.dumps(response["result"], indent=2)[:2000]
)  # first 2000 chars, it can be long

print("\n--- Trying our parsing function ---")
parsed = extract_peak_conditions(response["result"])
print(parsed)
