# Official Data Drop Zone

Place department-provided operational files here to replace derived POC intelligence without changing the dashboard or API contract.

Accepted files:

- `station_master.csv` or `station_master.xlsx`
- `fir_case_intelligence.csv` or `fir_case_intelligence.xlsx`
- `gis/ap_district_boundaries.geojson`
- `gis/excise_station_boundaries.geojson`
- `gis/checkposts.geojson`
- `gis/routes.geojson`
- `gis/storage_points.geojson`

If these files are absent, the pipeline uses the supplied aggregate crime, retailer, sales, brand, and label data plus a 208-station scaffold. All such rows are marked with source-status fields so judges can see what is official and what is integration-ready fallback intelligence.

Run after adding official files:

```powershell
python scripts\score_daily.py
python scripts\supabase_sync.py
```
