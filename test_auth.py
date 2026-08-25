"""One-time check: confirms the API key works before we spend credits
on a real analysis call. Delete this file once confirmed - it's not
part of the actual pipeline."""

from datetime import date, timedelta
from fortyguard import FortyGuardClient
from dotenv import load_dotenv

load_dotenv()

client = FortyGuardClient()
print("Base URL:", client.base_url)
print("API key :", client.api_key[:8] + "..." if client.api_key else "(missing)")

end_date = date.today().isoformat()
start_date = (date.today() - timedelta(days=30)).isoformat()

usage = client.fetch_api_key_custom_usage(start_date=start_date, end_date=end_date)
print("\nPlan/credits response:")
print(usage)
