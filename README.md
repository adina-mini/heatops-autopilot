![Tests](https://github.com/adina-mini/heatops-autopilot/actions/workflows/tests.yml/badge.svg)
# HeatOps Autopilot

**An autonomous AI agent that screens, investigates, decides, and acts on hyperlocal heat risk across operational sites — built for FortyGuard Hackathon'26 (Track 6: Agentic AI).**

## The problem

Organizations with outdoor worksites — construction, logistics, utilities — don't need to be told "it'll be hot today." They need to know which specific site is actually dangerous, how long the danger lasts, whether it overlaps working hours, and what to do about it, across every site they operate — not just one.

## What this does

Given a list of operational sites, HeatOps Autopilot autonomously:

1. **Screens** each site with a cheap real-time check — clearly safe sites are skipped, so expensive analysis is only spent where it's actually needed
2. **Investigates** potentially risky sites in depth using FortyGuard's Temperature API — real conditions from the most recent complete day, hours spent above a danger threshold, how long that danger persists continuously
3. **Assesses risk** with a transparent, deterministic scoring engine — not an LLM guessing, real arithmetic anyone can audit
4. **Decides** an operational action based on the risk level — monitor, notify supervisor, or reschedule work
5. **Acts** — sends a real automated email alert for HIGH/CRITICAL sites
6. **Logs** every decision, with the full evidence behind it, to a permanent audit trail

No human reviews each site individually. The agent runs the whole loop on its own, end to end, against live FortyGuard data.

## Why the risk score is deterministic
The scoring engine (`risk_engine.py`) combines four signals — peak temperature, hours above threshold, how long danger persists continuously, and whether it overlaps working hours — into a transparent 0-100 score, classified into LOW / MODERATE / HIGH / CRITICAL bands. This is a deliberate design choice: an operations manager needs to be able to ask "why did you flag this site" and get a real, checkable answer - not "the AI felt like it was dangerous." The thresholds are configurable product policy, not a medical or FortyGuard-mandated standard, and are designed to be tuned by whichever organization deploys this.

## Why screening matters

The agent doesn't blindly run the full expensive investigation on every site. A cheap initial check first determines whether a site is safely below the danger threshold (with a margin to account for the fact that the screening endpoint and the deep-investigation endpoint are different data layers that can occasionally disagree at the edges). Only sites that don't clear that bar get the full exceedance/persistence analysis. This is what makes the system agentic orchestration rather than a fixed loop - it decides where to spend effort, the same way a real operations team would triage before doing a deep dive on every site.

## Architecture

The pipeline runs one site at a time through these steps:

1. `data/sites.json` feeds into `graph.py`, the LangGraph pipeline
2. **`screen_site`** runs a cheap real-time check per site
3. Sites safely below the danger threshold are screened out and skip straight to risk assessment
4. Sites that need a closer look go through `investigate_exceedance` and `investigate_persistence`
5. **`assess_risk`** (in `risk_engine.py`) combines all the evidence into a score and risk level
6. **`decide_and_act`** (in `tools/action_tools.py`) decides the action, sends a real email for HIGH/CRITICAL sites, and writes the result to `audit_log.jsonl`
7. **`dashboard.html`** reads `audit_log.jsonl` and renders a master-detail dashboard — a sortable site list (worst risk first) alongside a detail panel showing the score breakdown, 24-hour temperature chart, and a step-by-step audit trail of the agent's actual decisions for the selected site


## FortyGuard endpoints used

- **`environmental_parameters`** - real conditions at a point (peak apparent temperature, humidity, full 24-hour curve), used for both screening and charting
- **`create_heatmap`** with `analytic_type=exceedance` / `persistence` - hours a small area around each site spends above the danger threshold, and how long that danger persists continuously

Both endpoints are on the Basic/All-plans tier - no Premium dependency.

## Real, verified data handling

- Every API call is real and has been tested against live FortyGuard data - not mocked in the final version (a `MOCK_MODE` flag exists and was used during early development, before API access opened)
- Runs against the most recent complete day supported by the API — FortyGuard's backend does not reliably resolve same-day requests, so `STUDY_DATE` is set to yesterday, not today
- Local caching (`data/cache/`) avoids re-paying for a site+date combination already fetched
- Site-area queries use a small bounding box (~150-300m) tuned to resolve to a handful of tiles around the actual point, not a wide district average
- Failures are handled gracefully - a single site's API error doesn't crash the whole run; it's logged and the pipeline continues with the remaining sites
- A known edge case: some site/date combinations return zero matching tiles for the heatmap layer (an underlying data gap, not a bug in this project); these are treated as 0 hours of exceedance/persistence rather than crashing, and the site's classification still stands on its temperature reading alone

## Known coverage limitation

FortyGuard's data is U.S.-only and most reliable in Sun Belt / high-heat metros. Pacific Northwest coordinates have shown a real data gap on the `environmental_parameters` endpoint (confirmed with FortyGuard support) - site selection in this project was adjusted accordingly.

## Tech stack

- **LangGraph** - agent orchestration, including conditional branching for the screening step
- **FortyGuard Temperature API** - real street-level heat data
- Deterministic risk-scoring engine (custom)
- SMTP email alerting for real automated action
- Chart.js dashboard with interactive hover (exact temperature and threshold status per hour)

## Testing

31 automated tests (`pytest`) cover the deterministic risk engine and action policy — boundary conditions for each risk band, the exact classification bug this project hit and fixed (a score of 79.7 falling through a gap between integer band boundaries), and the action-decision policy for every risk level. Tests run automatically on every push via GitHub Actions (badge at the top of this file).

Run locally:
```bash
pytest tests/ -v
```

## Running it

```bash
python -m venv venv
source venv/Scripts/activate
pip install -r requirements.txt

cp .env.example .env
# fill in your FortyGuard API key, and set MOCK_MODE=false for real data
python graph.py
python -m http.server 8000
```

Then open http://localhost:8000/dashboard.html

## Project structure

- `data/sites.json` — operational sites (name, coordinates, working hours)
- `data/cache/` — local cache of real API responses (git-ignored)
- `fortyguard/` — official FortyGuard Python client
- `tools/fortyguard_tools.py` — wraps the real API calls, screening, caching
- `tools/action_tools.py` — decides action, sends real email, writes audit log
- `risk_engine.py` — deterministic risk scoring
- `graph.py` — LangGraph pipeline, the agent itself
- `dashboard.html` — reads `audit_log.jsonl`, renders live charts
- `audit_log.jsonl` — permanent record of every agent decision
- `requirements.txt`

## Status

Core pipeline complete and verified against live FortyGuard data across 8 real U.S. sites, with real automated email alerts and a working dashboard.
