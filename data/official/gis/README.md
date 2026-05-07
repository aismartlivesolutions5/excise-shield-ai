# Official GIS Layers

Drop official GeoJSON files here when available:

- `ap_district_boundaries.geojson`
- `excise_station_boundaries.geojson`
- `checkposts.geojson`
- `routes.geojson`
- `storage_points.geojson`

The `/api/v1/gis/layers` endpoint automatically loads these files first. When absent, it falls back to generated district extents, 208 station centroids, route polylines, check-post markers, and storage markers from available project data.
