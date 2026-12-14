#!/usr/bin/env python3
"""
Refresh all local Parquet from BC open data (live pull).

Run manually or on a schedule:
  python3 ingest.py
"""

from __future__ import annotations

from write_fires_parquet import main as refresh_fires
from write_season_stats import main as refresh_season_stats


def main() -> None:
    print("=== Ingest: current fire points ===")
    refresh_fires()
    print("\n=== Ingest: season statistics ===")
    refresh_season_stats()
    print("\nIngest complete.")


if __name__ == "__main__":
    main()