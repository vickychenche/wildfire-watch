"""
Step 2 — fetch BC current-season fire points and peek at them.

Run:  python3 explore_fires.py

What this teaches:
  - How we talk to an ArcGIS FeatureServer (HTTP + JSON)
  - Why we paginate (max ~1000 rows per request)
  - What raw fields look like before we clean them into Parquet
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

# Layer 0 of the public BCWS active-fires FeatureServer
LAYER_URL = (
    "https://services6.arcgis.com/ubm4tcTYICKBpist/arcgis/rest/services/"
    "BCWS_ActiveFires_PublicView/FeatureServer/0/query"
)

PAGE_SIZE = 1000  # ArcGIS often caps around this


def fetch_page(offset: int) -> dict:
    """One page of features, starting at `offset`."""
    params = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "true",
        "outSR": "4326",  # WGS84 lat/lon for maps
        "resultOffset": offset,
        "resultRecordCount": PAGE_SIZE,
        "f": "json",
    }
    url = f"{LAYER_URL}?{urlencode(params)}"
    with urlopen(url, timeout=60) as response:
        return json.load(response)


def fetch_all_fires() -> list[dict]:
    """Keep requesting pages until the server says there is no more data."""
    all_features: list[dict] = []
    offset = 0
    while True:
        payload = fetch_page(offset)
        features = payload.get("features") or []
        all_features.extend(features)
        print(f"  fetched {len(features)} rows (total so far: {len(all_features)})")
        # If we got a full page AND exceededTransferLimit, there is more.
        if not features or not payload.get("exceededTransferLimit"):
            break
        offset += len(features)
    return all_features


def epoch_ms_to_date(value) -> str | None:
    """ArcGIS dates arrive as milliseconds since 1970-01-01 UTC."""
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()


def main() -> None:
    print("Downloading BC current-season fire points…")
    features = fetch_all_fires()
    print(f"\nTotal fires downloaded: {len(features)}")

    statuses = Counter(f["attributes"].get("FIRE_STATUS") for f in features)
    print("FIRE_STATUS counts:", dict(statuses))

    # "Active" for our site = not Out (you can tighten this later)
    active = [
        f
        for f in features
        if (f["attributes"].get("FIRE_STATUS") or "").strip().lower() != "out"
    ]
    print(f"Not Out (our working 'active' set): {len(active)}")

    print("\n--- First 5 rows (selected fields) ---")
    for feature in features[:5]:
        a = feature["attributes"]
        print(
            {
                "fire_number": a.get("FIRE_NUMBER"),
                "status": a.get("FIRE_STATUS"),
                "hectares": a.get("CURRENT_SIZE"),
                "lat": a.get("LATITUDE"),
                "lon": a.get("LONGITUDE"),
                "ignition_date": epoch_ms_to_date(a.get("IGNITION_DATE")),
                "fire_centre": a.get("FIRE_CENTRE"),
                "year": a.get("FIRE_YEAR"),
            }
        )


if __name__ == "__main__":
    main()
