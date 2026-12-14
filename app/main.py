"""
BC Fire Watch API

Routes we designed together:
  GET /fires/active              → active_fires()
  GET /stats/season?year=2023    → season_stats(year)   # year from request
  GET /stats/compare             → compare_seasons()    # all years
  GET /regions/activity          → regions_activity()
  GET /regions/activity?centre_id=7 → same, filtered (404 if unknown)
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.cache import cache, live_cache
from app.live import fetch_active_fires_live
from app.queries import (
    active_fires,
    compare_seasons,
    headlines,
    regions_activity,
    season_stats,
)
from fire_centres import FIRE_CENTRE_NAMES

app = FastAPI(title="BC Fire Watch", version="0.1.0")
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


@app.middleware("http")
async def block_cross_site_writes(request: Request, call_next):
    """Refuse cross-site state-changing requests when Sec-Fetch-Site is set."""
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        site = request.headers.get("sec-fetch-site")
        if site is not None and site not in ("same-origin", "none"):
            return JSONResponse({"detail": "cross-site writes blocked"}, status_code=403)
    return await call_next(request)


@app.get("/health")
def health():
    return {"ok": True, "service": "wildfire-watch"}


@app.get("/fires/active")
def get_active_fires(response: Response, source: str = "live"):
    """
    Default `source=live` pulls current points from BC ArcGIS (~15 min cache).
    Use `source=parquet` for the last on-disk ingest only.
    """
    if source == "parquet":
        data = cache.get_or_set("fires:active", active_fires)
        response.headers["X-Data-Source"] = "parquet"
    elif source == "live":
        data = live_cache.get_or_set("live:active", fetch_active_fires_live)
        response.headers["X-Data-Source"] = "bc_arcgis_live"
    else:
        raise HTTPException(status_code=400, detail="source must be live or parquet")
    return data


@app.get("/stats/season")
def get_season_stats(year: int, response: Response):
    # year comes from the request query string: ?year=2023
    data = cache.get_or_set(f"stats:season:{year}", lambda: season_stats(year))
    if data is None:
        raise HTTPException(status_code=404, detail=f"No season stats for {year}")
    response.headers["X-Data-Cache"] = "day"
    return data


@app.get("/stats/compare")
def get_stats_compare(response: Response):
    # all years for the chart
    data = cache.get_or_set("stats:compare", compare_seasons)
    response.headers["X-Data-Cache"] = "day"
    return data


@app.get("/regions/activity")
def get_regions_activity(response: Response, centre_id: int | None = None):
    # Optional filter: ?centre_id=7 (your design). Omit → all regions.
    data = cache.get_or_set("regions:activity", regions_activity)
    if centre_id is not None:
        if centre_id not in FIRE_CENTRE_NAMES:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown fire centre id {centre_id}",
            )
        data = [row for row in data if row.get("fire_centre_id") == centre_id]
        if not data:
            raise HTTPException(
                status_code=404,
                detail=f"No activity rows for centre_id={centre_id}",
            )
    response.headers["X-Data-Cache"] = "day"
    return data


@app.get("/stats/headlines")
def get_headlines(response: Response, live_active: bool = True):
    data = cache.get_or_set("stats:headlines", headlines)
    if live_active:
        active_list = live_cache.get_or_set("live:active", fetch_active_fires_live)
        data = {**data, "active_fires": len(active_list)}
        response.headers["X-Active-Source"] = "bc_arcgis_live"
    response.headers["X-Data-Cache"] = "day"
    return data


@app.post("/data/refresh")
def refresh_parquet():
    """Pull latest BC open data into Parquet and clear API caches (same-origin POST only)."""
    from ingest import main as run_ingest

    run_ingest()
    cache.clear()
    live_cache.clear()
    return {"ok": True, "message": "Parquet refreshed from BC; caches cleared"}


# Static frontend (we'll add index.html in the next step)
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
