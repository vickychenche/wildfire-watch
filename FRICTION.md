# Friction log (DuckDB / Parquet / BC data)

Running list of papercuts found while building BC Fire Watch. Best candidates become DuckDB issues or write-up material later.

## 1. BC historical perimeters missing 2025 (data quality)

**What happened:** BCGW historical fire perimeters (`MapServer/6`) returned **0 features** for `FIRE_YEAR=2025` in December 2026, even though catalogue text says prior seasons roll in on April 1.

**Why it hurts:** Season-comparison charts silently skip a year unless the pipeline checks for empty stats.

**What we did:** Fall back to the public BCBox seasonal KMZ (`BC Fire Perimeters 2025.kmz` via COMS `public=true`). That pack has the full 2025 season (~321 perimeters, ~885k ha).

## 1b. 2023 hectares look “too high” vs headlines — but KMZ agrees

**What happened:** ArcGIS historical sum for 2023 is **3,855,693 ha** (676 perimeters). Some public dashboards quote closer to **~2.8M ha**.

**Cross-check:** The BCBox KMZ `BC Fire Perimeters 2022-2024.kmz` rolls up to the **same** 2023 totals (676 fires, 3,855,693.3 ha, largest `G90288` at 768,915 ha). Top 10 fires alone are ~2.74M ha.

**Takeaway:** Our number matches BC’s perimeter products. Headline figures often use a different cut (reporting date, status filter, or excluding some polygons) — not a math bug in DuckDB.

## 2. Impossible ignition dates in BC point feed (1429 / 2044)

**What happened:** Two 2026 incidents had ArcGIS epoch dates that decode to `1429-12-23` and `2044-12-31`. Using `max(ignition_date)` for “last 7 days” made the window land in 2044 and look empty/wrong.

**What we did:** Null out dates outside 1980–2035 during Parquet write (`month=00` for unknown), and clamp the regions `as_of` query to the same range.

## 3. DuckDB 2.x removed `Relation.fetchone()`

**What happened:** Code written against older DuckDB examples called `.fetchone()` and failed on DuckDB 2.0.1 with: relations keep no result between calls.

**What we did:** Use `.fetchall()[0]` (or `.limit(1).fetchall()`) instead.

## 4. Points vs perimeters are different grains

**What happened:** Current season comes from **point** incidents; history from **perimeter** polygons. Counts and hectares will not match a dashboard that uses the other product.

**Why it hurts:** Recruiters (and you) will ask why 2023 ha ≠ some headline number online.

**What we did:** Store a `source` column on `season_stats` (`bc_historical_perimeters` vs `bc_current_points_parquet`) and call out the difference in the README / write-up.
