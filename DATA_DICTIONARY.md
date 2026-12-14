# Data dictionary (draft)

Source: [BCWS Active Fires FeatureServer](https://services6.arcgis.com/ubm4tcTYICKBpist/arcgis/rest/services/BCWS_ActiveFires_PublicView/FeatureServer/0) (BC Wildfire Service open data).

## Fields we will keep in Parquet

| Our column | Source field | Type | Units / notes |
|---|---|---|---|
| `fire_number` | `FIRE_NUMBER` | string | Official incident ID |
| `incident_name` | `INCIDENT_NAME` | string | Display name |
| `status` | `FIRE_STATUS` | string | Stage of control (e.g. Out, Under Control) |
| `hectares` | `CURRENT_SIZE` | float | Estimated size in **hectares** |
| `latitude` | `LATITUDE` | float | Decimal degrees |
| `longitude` | `LONGITUDE` | float | Decimal degrees |
| `ignition_date` | `IGNITION_DATE` | date | Converted from ArcGIS epoch milliseconds |
| `fire_out_date` | `FIRE_OUT_DATE` | date | Nullable; same conversion |
| `fire_centre_id` | `FIRE_CENTRE` | int | Numeric region code |
| `fire_centre_name` | (lookup) | string | Mapped from id (e.g. Kamloops) |
| `cause` | `FIRE_CAUSE` | string | Suspected cause |
| `fire_url` | `FIRE_URL` | string | BC incident page |
| `season_year` | `FIRE_YEAR` | int | Fire season year |
| `month` | from `IGNITION_DATE` | int | 1–12; used for Parquet partition |

## Important rules

- **Active fires** on the site = rows where `status` is not `Out` (current-season feed includes extinguished fires).
- **Pagination**: download in pages of 1000; do not assume one HTTP response is complete.
- Geometry for the map MVP = point (`latitude` / `longitude`), not perimeter polygons.

## `data/season_stats/year=YYYY/stats.parquet`

One row per fire season for the comparison chart.

| Column | Source | Type | Units / notes |
|---|---|---|---|
| `season_year` | `FIRE_YEAR` / partition | int | Fire season year |
| `fire_count` | count of fires | int | Historical = perimeter records; 2026 = point records |
| `hectares_total` | sum of sizes | float | Hectares |
| `largest_fire_hectares` | max size | float | Hectares |
| `largest_fire_number` | fire with max size | string | Official ID |
| `source` | pipeline | string | `bc_historical_perimeters`, `bcbox_seasonal_kmz`, or `bc_current_points_parquet` |

Historical years (when present in ArcGIS): [BC Wildfire Fire Perimeters - Historical](https://catalogue.data.gov.bc.ca/dataset/22c7cb44-1463-48f7-8e47-88857f207702) via BCGW MapServer layer 6 `outStatistics`.

Fallback for gaps (e.g. 2025): public BCBox KMZ packs listed at COMS  
`GET https://coms.api.gov.bc.ca/api/v1/object?bucketId=9d097106-f945-4461-ac48-494671dfe5e0&public=true`  
(e.g. `BC Fire Perimeters 2025.kmz`).
