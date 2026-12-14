"""
Step 3 — normalize current-season fires and write year/month Parquet.

Run:  python3 write_fires_parquet.py

Layout written:
  data/fires/year=YYYY/month=MM/fires.parquet

Why partition this way?
  - year=  → season comparisons (scan one year or many)
  - month= → current-season “this week / last 30 days” style filters stay cheap
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from explore_fires import epoch_ms_to_date, fetch_all_fires
from fire_centres import fire_centre_name

DATA_ROOT = Path("data/fires")

# BC open data occasionally ships impossible epochs (we saw 1429 and 2044).
DATE_MIN = date(1980, 1, 1)
DATE_MAX = date(2035, 12, 31)


def _valid_iso_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    if parsed < DATE_MIN or parsed > DATE_MAX:
        return None
    return value


def features_to_dataframe(features: list[dict]) -> pd.DataFrame:
    rows = []
    for feature in features:
        a = feature["attributes"]
        ignition = _valid_iso_date(epoch_ms_to_date(a.get("IGNITION_DATE")))
        out_date = _valid_iso_date(epoch_ms_to_date(a.get("FIRE_OUT_DATE")))
        ignition_dt = datetime.strptime(ignition, "%Y-%m-%d").date() if ignition else None
        season_year = int(a["FIRE_YEAR"]) if a.get("FIRE_YEAR") is not None else (
            ignition_dt.year if ignition_dt else None
        )
        # Unknown/bad ignition dates go to month=00 so we still keep the row.
        month = ignition_dt.month if ignition_dt else 0
        centre_id = a.get("FIRE_CENTRE")
        rows.append(
            {
                "fire_number": a.get("FIRE_NUMBER"),
                "incident_name": a.get("INCIDENT_NAME"),
                "status": a.get("FIRE_STATUS"),
                "hectares": float(a["CURRENT_SIZE"])
                if a.get("CURRENT_SIZE") is not None
                else None,
                "latitude": a.get("LATITUDE"),
                "longitude": a.get("LONGITUDE"),
                "ignition_date": ignition,
                "fire_out_date": out_date,
                "fire_centre_id": int(centre_id) if centre_id is not None else None,
                "fire_centre_name": fire_centre_name(centre_id),
                "cause": a.get("FIRE_CAUSE"),
                "fire_url": a.get("FIRE_URL"),
                "season_year": season_year,
                "month": month,
            }
        )
    df = pd.DataFrame(rows)
    # Enforce types DuckDB/Parquet will thank us for later
    df["hectares"] = pd.to_numeric(df["hectares"], errors="coerce")
    df["ignition_date"] = pd.to_datetime(df["ignition_date"], errors="coerce")
    df["fire_out_date"] = pd.to_datetime(df["fire_out_date"], errors="coerce")
    return df


def write_partitions(df: pd.DataFrame) -> list[Path]:
    """Write one Parquet file per (season_year, month). Idempotent overwrite."""
    written: list[Path] = []
    grouped = df.dropna(subset=["season_year", "month"]).groupby(
        ["season_year", "month"], sort=True
    )
    for (year, month), part in grouped:
        year_i, month_i = int(year), int(month)
        out_dir = DATA_ROOT / f"year={year_i}" / f"month={month_i:02d}"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "fires.parquet"
        part.to_parquet(out_path, index=False)
        written.append(out_path)
        print(f"  wrote {len(part):4d} rows → {out_path}")
    return written


def peek_with_duckdb() -> None:
    """Prove we can query the hive-style folders with DuckDB."""
    con = duckdb.connect()
    # hive_partitioning reads year= / month= from the folder names
    rel = con.read_parquet(str(DATA_ROOT / "**/*.parquet"), hive_partitioning=True)
    con.register("fires", rel)

    print("\n--- DuckDB: rows per month ---")
    print(
        con.sql(
            """
            SELECT year, month, count(*) AS fires,
                   round(sum(hectares), 1) AS hectares
            FROM fires
            GROUP BY 1, 2
            ORDER BY 1, 2
            """
        ).df().to_string(index=False)
    )

    print("\n--- DuckDB: active (status != 'Out') ---")
    print(
        con.sql(
            """
            SELECT fire_number, status, hectares, fire_centre_name, ignition_date
            FROM fires
            WHERE lower(status) != 'out'
            ORDER BY hectares DESC NULLS LAST
            """
        ).df().to_string(index=False)
    )
    con.close()


def main() -> None:
    print("Fetching fires…")
    features = fetch_all_fires()
    df = features_to_dataframe(features)
    print(f"Normalized {len(df)} rows")
    print("Writing Parquet partitions…")
    write_partitions(df)
    peek_with_duckdb()
    print(f"\nDone at {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
