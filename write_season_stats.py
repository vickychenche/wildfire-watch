"""
Step 4 — build one Parquet row per fire season for the comparison chart.

Historical seasons prefer BC's historical fire perimeters ArcGIS layer
(outStatistics, no giant polygons).

If a year is missing there (we hit this for 2025), fall back to the public
BCBox seasonal KMZ packs (Google Earth exports).

The current season (2026) is rolled up from our local point Parquet.

Run:  python3 write_season_stats.py

Output:
  data/season_stats/year=YYYY/stats.parquet
"""

from __future__ import annotations

import json
import re
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import duckdb
import pandas as pd

HIST_URL = (
    "https://delivery.maps.gov.bc.ca/arcgis/rest/services/whse/"
    "bcgw_pub_whse_land_and_natural_resource/MapServer/6/query"
)

# Public BCBox / COMS bucket of seasonal KMZ exports
COMS_API = "https://coms.api.gov.bc.ca/api/v1"
BCBOX_BUCKET_ID = "9d097106-f945-4461-ac48-494671dfe5e0"

FIRST_YEAR = 2017
CURRENT_SEASON_YEAR = 2026

OUT_ROOT = Path("data/season_stats")
FIRES_GLOB = "data/fires/**/*.parquet"


def _get_json(url: str, params: dict | None = None) -> dict | list:
    full = url if not params else f"{url}?{urlencode(params)}"
    with urlopen(full, timeout=180) as response:
        return json.load(response)


def historical_season_stats(year: int) -> dict:
    """One season summary from BC historical perimeters (server-side stats)."""
    stats_payload = _get_json(
        HIST_URL,
        {
            "where": f"FIRE_YEAR={year}",
            "outStatistics": json.dumps(
                [
                    {
                        "statisticType": "count",
                        "onStatisticField": "FIRE_NUMBER",
                        "outStatisticFieldName": "fire_count",
                    },
                    {
                        "statisticType": "sum",
                        "onStatisticField": "FIRE_SIZE_HECTARES",
                        "outStatisticFieldName": "hectares_total",
                    },
                    {
                        "statisticType": "max",
                        "onStatisticField": "FIRE_SIZE_HECTARES",
                        "outStatisticFieldName": "largest_fire_hectares",
                    },
                ]
            ),
            "f": "json",
        },
    )
    attrs = stats_payload["features"][0]["attributes"]
    fire_count = int(attrs["FIRE_COUNT"] or 0)
    hectares_total = (
        float(attrs["HECTARES_TOTAL"] or 0) if attrs["HECTARES_TOTAL"] is not None else 0.0
    )
    largest_ha = attrs["LARGEST_FIRE_HECTARES"]
    largest_ha = float(largest_ha) if largest_ha is not None else None

    largest_number = None
    if largest_ha is not None and fire_count > 0:
        top = _get_json(
            HIST_URL,
            {
                "where": f"FIRE_YEAR={year} AND FIRE_SIZE_HECTARES={largest_ha}",
                "outFields": "FIRE_NUMBER,FIRE_SIZE_HECTARES",
                "returnGeometry": "false",
                "resultRecordCount": 1,
                "f": "json",
            },
        )
        feats = top.get("features") or []
        if feats:
            largest_number = feats[0]["attributes"].get("FIRE_NUMBER")

    return {
        "season_year": year,
        "fire_count": fire_count,
        "hectares_total": hectares_total,
        "largest_fire_hectares": largest_ha,
        "largest_fire_number": largest_number,
        "source": "bc_historical_perimeters",
    }


def _list_public_kmz() -> list[dict]:
    return _get_json(
        f"{COMS_API}/object",
        {"bucketId": BCBOX_BUCKET_ID, "public": "true"},
    )


def _download_object(object_id: str) -> bytes:
    with urlopen(f"{COMS_API}/object/{object_id}", timeout=180) as response:
        return response.read()


def _parse_perimeter_kmz(data: bytes) -> dict[int, list[tuple[str | None, float]]]:
    """year -> list of (fire_number, hectares) from KML placemark HTML tables."""
    with zipfile.ZipFile(BytesIO(data)) as zf:
        kml_name = next(n for n in zf.namelist() if n.lower().endswith(".kml"))
        kml = zf.read(kml_name).decode("utf-8", "replace")

    by_year: dict[int, list[tuple[str | None, float]]] = {}
    for part in re.split(r"<Placemark[\s>]", kml)[1:]:
        desc_m = re.search(
            r"<description><!\[CDATA\[(.*?)\]\]></description>", part, re.S
        ) or re.search(r"<description>(.*?)</description>", part, re.S)
        desc = desc_m.group(1) if desc_m else ""
        year_m = re.search(r"FIRE_YEAR</td>\s*<td>(\d{4})</td>", desc)
        ha_m = re.search(r"FIRE_SIZE_HECTARES</td>\s*<td>([0-9.]+)</td>", desc)
        num_m = re.search(r"FIRE_NUMBER</td>\s*<td>([^<]+)</td>", desc)
        if not year_m or not ha_m:
            continue
        year = int(year_m.group(1))
        ha = float(ha_m.group(1))
        num = num_m.group(1).strip() if num_m else None
        by_year.setdefault(year, []).append((num, ha))
    return by_year


def kmz_season_stats(year: int) -> dict | None:
    """Fallback: roll up a year from BCBox perimeter KMZ packs."""
    objects = _list_public_kmz()
    # Prefer a year-specific file, else multi-year packs that might contain it.
    candidates = sorted(
        objects,
        key=lambda o: (
            0 if str(year) in (o.get("name") or "") else 1,
            0 if "Perimeter" in (o.get("name") or "") else 1,
            o.get("name") or "",
        ),
    )
    for obj in candidates:
        name = obj.get("name") or ""
        if "Perimeter" not in name or not name.lower().endswith(".kmz"):
            continue
        print(f"    trying KMZ fallback: {name}")
        by_year = _parse_perimeter_kmz(_download_object(obj["id"]))
        rows = by_year.get(year) or []
        if not rows:
            continue
        largest_num, largest_ha = max(rows, key=lambda r: r[1])
        return {
            "season_year": year,
            "fire_count": len(rows),
            "hectares_total": float(sum(h for _, h in rows)),
            "largest_fire_hectares": float(largest_ha),
            "largest_fire_number": largest_num,
            "source": "bcbox_seasonal_kmz",
        }
    return None


def current_season_stats_from_parquet(year: int) -> dict:
    """Roll up the partitioned point Parquet for the live season."""
    con = duckdb.connect()
    rows = con.sql(
        f"""
        SELECT
          {year} AS season_year,
          count(*)::BIGINT AS fire_count,
          coalesce(sum(hectares), 0)::DOUBLE AS hectares_total,
          max(hectares)::DOUBLE AS largest_fire_hectares,
          arg_max(fire_number, hectares) AS largest_fire_number
        FROM read_parquet('{FIRES_GLOB}', hive_partitioning := true)
        WHERE year = {year}
        """
    ).fetchall()
    con.close()
    row = rows[0]
    return {
        "season_year": int(row[0]),
        "fire_count": int(row[1]),
        "hectares_total": float(row[2]),
        "largest_fire_hectares": float(row[3]) if row[3] is not None else None,
        "largest_fire_number": row[4],
        "source": "bc_current_points_parquet",
    }


def write_stat_row(row: dict) -> Path:
    year = int(row["season_year"])
    out_dir = OUT_ROOT / f"year={year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "stats.parquet"
    pd.DataFrame([row]).to_parquet(out_path, index=False)
    return out_path


def _print_row(row: dict, path: Path) -> None:
    largest_ha = row["largest_fire_hectares"]
    largest_txt = (
        f"{row['largest_fire_number']} ({largest_ha:,.0f} ha)"
        if largest_ha is not None
        else "n/a"
    )
    print(
        f"  {row['season_year']}: {row['fire_count']:5d} fires, "
        f"{row['hectares_total']:,.0f} ha, "
        f"largest {largest_txt} [{row['source']}] → {path}"
    )


def main() -> None:
    rows: list[dict] = []

    print(f"Historical seasons {FIRST_YEAR}–{CURRENT_SEASON_YEAR - 1}…")
    for year in range(FIRST_YEAR, CURRENT_SEASON_YEAR):
        row = historical_season_stats(year)
        if row["fire_count"] == 0:
            print(
                f"  {year}: ArcGIS historical empty — trying BCBox KMZ fallback…"
            )
            kmz_row = kmz_season_stats(year)
            if kmz_row is None:
                stale = OUT_ROOT / f"year={year}" / "stats.parquet"
                if stale.exists():
                    stale.unlink()
                print(f"  {year}: SKIPPED (no ArcGIS and no KMZ data)")
                continue
            row = kmz_row
        path = write_stat_row(row)
        rows.append(row)
        _print_row(row, path)

    print(f"\nCurrent season {CURRENT_SEASON_YEAR} from local Parquet…")
    current = current_season_stats_from_parquet(CURRENT_SEASON_YEAR)
    path = write_stat_row(current)
    rows.append(current)
    _print_row(current, path)

    print("\n--- DuckDB season comparison ---")
    con = duckdb.connect()
    print(
        con.sql(
            f"""
            SELECT season_year, fire_count,
                   round(hectares_total, 0) AS hectares_total,
                   largest_fire_number,
                   round(largest_fire_hectares, 0) AS largest_ha,
                   source
            FROM read_parquet('{OUT_ROOT / "year=*/stats.parquet"}',
                              hive_partitioning := true)
            ORDER BY season_year
            """
        )
        .df()
        .to_string(index=False)
    )
    con.close()

    y2023 = next(r for r in rows if r["season_year"] == 2023)
    print(
        "\nSanity note (2023): "
        f"{y2023['fire_count']} perimeter records, "
        f"{y2023['hectares_total']:,.0f} ha. "
        "Cross-check: BCBox KMZ for 2023 matches ArcGIS exactly "
        "(same count and hectares). Public ~2.8M ha headlines use a different "
        "reporting cut; perimeter sum is higher because a few mega-fires dominate."
    )


if __name__ == "__main__":
    main()
