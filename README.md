
## Why the risk score is deterministic, not LLM-generated

The scoring engine (`risk_engine.py`) combines four signals — temperature, hours above threshold, how long danger persists continuously, and whether it overlaps working hours — into a transparent 0-100 score. This is a deliberate design choice: an operations manager needs to be able to ask "why did you flag this site" and get a real answer, not "the AI felt like it was dangerous." The LLM/agent layer uses this score as evidence for its decision — it doesn't invent it.

## Running it

```bash
python -m venv venv
source venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt

cp .env.example .env
# fill in your FortyGuard API key and (optional) email alert credentials

python graph.py           # runs the full pipeline across all sites in data/sites.json
python -m http.server 8000
# open http://localhost:8000/dashboard.html
```

Set `MOCK_MODE=false` in `.env` once your FortyGuard API key is confirmed working — the pipeline logic is identical either way, only the data source changes.

## Built with

- **LangGraph** — agent orchestration
- **FortyGuard Temperature API** — real street-level heat data (`environmental_parameters`, `create_heatmap` with exceedance/persistence analysis)
- Deterministic risk-scoring engine (custom)
- SMTP email alerting for real automated action

## Status

Core pipeline complete and tested. See `data/sites.json` for the current test site set.