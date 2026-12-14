"""
Step 5 — the four DuckDB query shapes the API will expose.

Run a quick demo:
  python3 -m app.queries
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
FIRES_GLOB = str(ROOT / "data" / "fires" / "**" / "*.parquet")
STATS_GLOB = str(ROOT / "data" / "season_stats" / "year=*" / "stats.parquet")
CURRENT_SEASON_YEAR = 2026


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect()


def active_fires(con: duckdb.DuckDBPyConnection | None = None) -> list[dict]:
    """Current-season fires that are not Out (map + active headline)."""
    own = con is None
    con = con or connect()
    rows = con.sql(
        f"""
        SELECT
          fire_number,
          incident_name,
          status,
          hectares,
          latitude,
          longitude,
          ignition_date,
          fire_centre_id,
          fire_centre_name,
          cause,
          fire_url,
          season_year
        FROM read_parquet('{FIRES_GLOB}', hive_partitioning := true)
        WHERE lower(coalesce(status, '')) != 'out'
        ORDER BY hectares DESC NULLS LAST, fire_number
        """
    ).fetchdf()
    if own:
        con.close()
    return _records(rows)


def season_stats(
    year: int, con: duckdb.DuckDBPyConnection | None = None
) -> dict | None:
    """Totals for one season from season_stats Parquet."""
    own = con is None
    con = con or connect()
    rows = con.sql(
        f"""
        SELECT
          season_year,
          fire_count,
          hectares_total,
          largest_fire_hectares,
          largest_fire_number,
          source
        FROM read_parquet('{STATS_GLOB}', hive_partitioning := true)
        WHERE season_year = {int(year)}
        """
    ).fetchdf()
    if own:
        con.close()
    if rows.empty:
        return None
    return _records(rows)[0]


def compare_seasons(con: duckdb.DuckDBPyConnection | None = None) -> list[dict]:
    """All seasons for the comparison chart."""
    own = con is None
    con = con or connect()
    rows = con.sql(
        f"""
        SELECT
          season_year,
          fire_count,
          hectares_total,
          largest_fire_hectares,
          largest_fire_number,
          source
        FROM read_parquet('{STATS_GLOB}', hive_partitioning := true)
        ORDER BY season_year
        """
    ).fetchdf()
    if own:
        con.close()
    return _records(rows)


def regions_activity(
    con: duckdb.DuckDBPyConnection | None = None,
    as_of: date | None = None,
) -> list[dict]:
    """
    Fires and hectares by fire centre for the last 7 and 30 days of the dataset.

    Windows are relative to the latest ignition_date we have (or as_of),
    not necessarily wall-clock today — honest for off-season / stale extracts.
    """
    own = con is None
    con = con or connect()
    if as_of is None:
        latest = con.sql(
            f"""
            SELECT max(cast(ignition_date AS DATE))
            FROM read_parquet('{FIRES_GLOB}', hive_partitioning := true)
            WHERE ignition_date IS NOT NULL
              AND cast(ignition_date AS DATE) BETWEEN DATE '1980-01-01' AND DATE '2035-12-31'
            """
        ).fetchall()[0][0]
        as_of = latest if latest is not None else date.today()
    if hasattr(as_of, "date"):
        as_of = as_of.date()

    start_7 = as_of - timedelta(days=6)
    start_30 = as_of - timedelta(days=29)

    rows = con.sql(
        f"""
        WITH base AS (
          SELECT
            fire_centre_id,
            fire_centre_name,
            hectares,
            cast(ignition_date AS DATE) AS ignition_day
          FROM read_parquet('{FIRES_GLOB}', hive_partitioning := true)
        )
        SELECT
          fire_centre_id,
          fire_centre_name,
          count(*) FILTER (
            WHERE ignition_day BETWEEN DATE '{start_7}' AND DATE '{as_of}'
          )::BIGINT AS fires_7d,
          coalesce(sum(hectares) FILTER (
            WHERE ignition_day BETWEEN DATE '{start_7}' AND DATE '{as_of}'
          ), 0)::DOUBLE AS hectares_7d,
          count(*) FILTER (
            WHERE ignition_day BETWEEN DATE '{start_30}' AND DATE '{as_of}'
          )::BIGINT AS fires_30d,
          coalesce(sum(hectares) FILTER (
            WHERE ignition_day BETWEEN DATE '{start_30}' AND DATE '{as_of}'
          ), 0)::DOUBLE AS hectares_30d
        FROM base
        GROUP BY 1, 2
        ORDER BY hectares_30d DESC NULLS LAST, fire_centre_name
        """
    ).fetchdf()
    if own:
        con.close()
    out = _records(rows)
    for row in out:
        row["as_of"] = as_of.isoformat()
        row["window_7d_start"] = start_7.isoformat()
        row["window_30d_start"] = start_30.isoformat()
    return out


def headlines(con: duckdb.DuckDBPyConnection | None = None) -> dict:
    """Three headline numbers for the page top."""
    own = con is None
    con = con or connect()
    active = active_fires(con)
    season = season_stats(CURRENT_SEASON_YEAR, con) or {}
    regions = regions_activity(con)
    fires_week = int(sum(r["fires_7d"] for r in regions)) if regions else 0
    as_of = regions[0]["as_of"] if regions else None
    if own:
        con.close()
    return {
        "active_fires": len(active),
        "hectares_this_season": season.get("hectares_total"),
        "fires_this_week": fires_week,
        "season_year": CURRENT_SEASON_YEAR,
        "as_of": as_of,
    }


def _records(df) -> list[dict]:
    """DataFrame -> list[dict] with timestamps/dates as ISO strings."""
    if df.empty:
        return []
    cleaned = df.copy()
    for col in cleaned.columns:
        if str(cleaned[col].dtype).startswith("datetime"):
            cleaned[col] = cleaned[col].astype("object")
            cleaned[col] = cleaned[col].where(cleaned[col].notna(), None)
            cleaned[col] = cleaned[col].apply(
                lambda v: v.isoformat() if hasattr(v, "isoformat") else v
            )
    return cleaned.to_dict(orient="records")


def demo() -> None:
    con = connect()
    print("=== headlines ===")
    print(headlines(con))
    print("\n=== active ===")
    for row in active_fires(con):
        print(row)
    print("\n=== season 2023 ===")
    print(season_stats(2023, con))
    print("\n=== season 2025 (KMZ-backed) ===")
    print(season_stats(2025, con))
    print("\n=== compare ===")
    for row in compare_seasons(con):
        print(
            row["season_year"],
            row["fire_count"],
            round(row["hectares_total"] or 0),
            row["source"],
        )
    print("\n=== regions ===")
    for row in regions_activity(con):
        print(
            row["fire_centre_name"],
            "7d",
            row["fires_7d"],
            "30d",
            row["fires_30d"],
            "ha30",
            round(row["hectares_30d"] or 0, 1),
            "as_of",
            row["as_of"],
        )
    con.close()


if __name__ == "__main__":
    demo()
