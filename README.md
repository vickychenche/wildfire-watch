# BC Fire Watch

Live BC wildfire dashboard: active fires on a map, season comparison, and regional activity — built on **Python, Parquet, DuckDB, and FastAPI**.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 ingest.py                   # refresh all Parquet from BC (or run the API with live active fires)
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

**Active fires on the map** default to a **live pull** from BC’s ArcGIS API (cached ~15 minutes). Season charts and regional activity still read committed Parquet until ingest runs.

### GitHub (`wildfire-watch`)

Code is pushed to Cursor git on `main`. To put it on GitHub as **`vickychenche/wildfire-watch`**, click **Create repo** in Grok Build and use the name **`wildfire-watch`** (or create that empty repo on GitHub, add `origin`, and push).

```bash
mkdir -p ~/code && cd ~/code
git clone git@github.com:vickychenche/wildfire-watch.git
# or HTTPS: git clone https://github.com/vickychenche/wildfire-watch.git
```

Daily ingest runs via [.github/workflows/ingest.yml](.github/workflows/ingest.yml) after the GitHub repo exists and Actions are enabled.

Open http://127.0.0.1:8765/

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/fires/active` | Non-Out fires — **live BC API by default** (`?source=parquet` for disk only) |
| POST | `/data/refresh` | Re-download Parquet from BC and clear caches |
| GET | `/stats/headlines` | Active count, season hectares, fires this week |
| GET | `/stats/season?year=2023` | One season totals |
| GET | `/stats/compare` | All seasons for the chart |
| GET | `/regions/activity` | All fire centres, 7d/30d |
| GET | `/regions/activity?centre_id=7` | One centre (`404` if unknown) |

Live active-fire responses are cached ~15 minutes. Parquet-backed stats are cached per UTC calendar day.

## Data layout (hive partitions)

```text
data/fires/year=YYYY/month=MM/fires.parquet
data/season_stats/year=YYYY/stats.parquet
```

See [DATA_DICTIONARY.md](DATA_DICTIONARY.md) and [FRICTION.md](FRICTION.md).

## Sources

- BC Wildfire Service active fires / historical perimeters (ArcGIS / BCGW)
- BCBox seasonal KMZ packs when historical ArcGIS is missing a year (e.g. 2025)
