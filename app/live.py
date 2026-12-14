"""Pull current-season fires directly from BC's public ArcGIS API."""

from __future__ import annotations

from explore_fires import fetch_all_fires
from write_fires_parquet import features_to_dataframe

from app.queries import _records


def fetch_active_fires_live() -> list[dict]:
    """All current-season points where status is not Out."""
    df = features_to_dataframe(fetch_all_fires())
    active = df[df["status"].astype(str).str.strip().str.lower() != "out"].copy()
    active = active.sort_values(by="hectares", ascending=False, na_position="last")
    columns = [
        "fire_number",
        "incident_name",
        "status",
        "hectares",
        "latitude",
        "longitude",
        "ignition_date",
        "fire_centre_id",
        "fire_centre_name",
        "cause",
        "fire_url",
        "season_year",
    ]
    return _records(active[columns])