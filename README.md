# ExciseShield AI

AI-Driven Enforcement Intelligence System for the Andhra Pradesh Prohibition & Excise Department.

## Quick Start

```bash
cd exciseshield-ai
python scripts/score_daily.py
python scripts/train_models.py
npm install --prefix frontend
npm run build --prefix frontend
python -m uvicorn backend.app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs  
React dashboard: http://localhost:8000/app/

## What It Does

| Module | Output |
| --- | --- |
| Data Pipeline | Cleans department Excel files and repairs ambiguous Indian DD-MM-YYYY sales dates |
| Sales Anomaly Engine | Isolation Forest + robust z-score on 632K retailer sales records |
| Hotspot Engine | Temporal crime trend prediction for ID liquor, NDPL, spurious, DPL, and ganja |
| Risk Engine | 0-100 outlet and district risk scores with reason codes |
| Case Intelligence Layer | Case-location, offender, family, kingpin, route, check-post, storage, station, and graph-link tables |
| Vehicle Seizure Tracking | Vehicle watchlist, seizure route events, route confidence, and GPS-style start/seizure/end points |
| FIR NLP Engine | Extracts persons, NIC IDs, vehicles, routes, check posts, storage points, and crime types from FIR text |
| Alert Engine | Top 100 daily enforcement alerts enriched with probable route/offender/MO context |
| Daily Raid Planner | Station-wise inspection plan with route, check-post, storage, offender, kingpin, timing, and evidence fields |
| Officer Mobile PWA + Native Scaffold | Phone-friendly field alert queue at `/mobile/` and React Native scaffold in `mobile_native/` |
| React Dashboard | Mobile-responsive command center, hotspot map, outlet risk, alert queue, raid planner, route watchlist, repeat offender graph, evidence/explainability, FIR NLP |
| FastAPI | Risk, alert, route, check-post, storage, case, offender, kingpin, and explanation endpoints |
| Daily Briefing | Live command-center API showing today's top 10 high-risk locations, 5 urgent shops, route warnings, and validation status |
| Product Compliance | Brand master vs label-approval mismatch watchlist for suspicious product intelligence |
| Governance | Officer-role login scaffold, Supabase Auth user mapping schema, station/district RLS, SQLite-backed audit log, persistent feedback, and pilot feedback learning summary |
| Supabase Database | SQL schema, PostGIS/pgvector tables, officer-role RLS policies, sync script, and optional Supabase-backed API reads |
| Officer Copilot | Tool-grounded chatbot for daily priorities, urgent shops, vendor explanations, routes, offenders, and product mismatch checks |

## Current Pipeline Output

- 4,899 active retailers scored
- 99 critical outlets and 295 high-risk outlets
- 492 case-intelligence patterns with official data import hooks
- 252 offender profiles
- 127 repeat offender networks
- 34 kingpin profiles
- 5 route watchlist corridors
- 10 check-post watchlist entries
- 43 storage-point watchlist entries
- 492 vehicle watchlist entries
- 492 seizure route events
- 250 FIR-style records processed
- 2,250 FIR NLP entities extracted
- 2,750 FIR NLP linkages extracted
- 5,412 graph linkage edges
- 1,947 graph centrality nodes
- 2,366 product/brand rows scanned against label approvals
- 244 products without matched label approval and 309 label-master exceptions

## Validation Position

The validation report is intentionally conservative:

- Hotspot classifier uses temporal holdout validation.
- Operational raid targeting uses Precision@Top-K. Current rerun reports 87.5% Precision@Top-8 and 73.8% best global hotspot accuracy. These are reported separately and not overstated.
- Retailer anomaly model accuracy is pseudo-label accuracy only, because confirmed inspection/FIR outcomes are not present in the supplied data.
- Full confirmed >=90% risk accuracy requires pilot inspection outcomes or FIR-level labels.

## Data Files Required

- `MONTH WISE DATA ID NDPL DPL GANJA FROM 2019 TO 09-02-2026.xlsx`
- `Retailer Info.xlsx`
- `Retailer Wise Sales(in).xlsx`
- `Retailer Sales Year wise -1.xlsx`
- `Brand & Supplier Info.xlsx`
- `Label Approvals_2025_2026.xlsx`
- `Statement Pharma Molasses and Distillery March 26.xlsx`

## API Endpoints

```text
GET  /api/v1/health
GET  /api/v1/dashboard/overview
GET  /api/v1/dashboard/daily-briefing
GET  /api/v1/dashboard/live-briefing
GET  /api/v1/dashboard/live-status
GET  /api/v1/risk/outlets
GET  /api/v1/risk/outlets/{vendor_code}
GET  /api/v1/risk/stations
GET  /api/v1/risk/hotspots
GET  /api/v1/risk/routes
GET  /api/v1/risk/checkposts
GET  /api/v1/risk/vehicles
GET  /api/v1/risk/seizure-routes
GET  /api/v1/risk/storage-points
GET  /api/v1/risk/cases
GET  /api/v1/alerts/today
GET  /api/v1/alerts/raid-plan
GET  /api/v1/alerts/{alert_id}
GET  /api/v1/explain/{entity_type}/{entity_id}
GET  /api/v1/repeat-offenders
GET  /api/v1/kingpins
GET  /api/v1/entity-links
GET  /api/v1/graph-centrality
GET  /api/v1/fir-nlp/entities
GET  /api/v1/fir-nlp/linkages
GET  /api/v1/gis/layers
GET  /api/v1/products/summary
GET  /api/v1/products/compliance
GET  /api/v1/products/label-exceptions
GET  /api/v1/auth/roles
POST /api/v1/auth/login
POST /api/v1/chat/message
POST /api/v1/ingest/enforcement-event
GET  /api/v1/ingest/live-events
POST /api/v1/officer-feedback
GET  /api/v1/pilot/feedback-learning
GET  /api/v1/audit-log
```

## Supabase

Schema: `supabase/schema.sql`

Load generated data after applying the schema:

```bash
python scripts/supabase_sync.py
```

Set `DATABASE_BACKEND=supabase` to make the FastAPI data getters prefer Supabase and fall back to local CSV/JSON if a table is missing.

Keep `SUPABASE_SERVICE_ROLE_KEY` backend-only. React does not need the service key.

Mobile field UI: `http://localhost:8000/mobile/`

Native mobile scaffold: `mobile_native/`

## Official Data Integration

The available files do not contain confirmed FIR-level accused, vehicle, route, check-post, storage, or kingpin records. The code now provides an official data contract under `data/official/`:

- `station_master.csv` / `.xlsx`
- `fir_case_intelligence.csv` / `.xlsx`
- `gis/ap_district_boundaries.geojson`
- `gis/excise_station_boundaries.geojson`
- `gis/checkposts.geojson`
- `gis/routes.geojson`
- `gis/storage_points.geojson`

When official files are absent, the case intelligence layer uses aggregate crime trends, outlet risk, retailer coordinates, and a 208-station scaffold. Those rows are marked with source-status fields. When official FIR, seizure, vehicle, check-post, storage, station, and GIS files are added, the same dashboard and API contracts consume them directly.
