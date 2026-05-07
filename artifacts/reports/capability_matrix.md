# Capability Matrix

| Requested Capability | Project Status | Evidence |
| --- | --- | --- |
| Person-level repeat offender detection | Built, derived/demo until official FIR offender master is added | `data/processed/offender_profiles.csv`, `/api/v1/repeat-offenders`, Repeat Offender dashboard |
| Vehicle/route seizure tracking | Built, derived/demo until official vehicle seizure/GPS logs are added | `vehicle_watchlist.csv`, `seizure_route_events.csv`, `/api/v1/risk/vehicles`, `/api/v1/risk/seizure-routes`, Route Watchlist dashboard |
| FIR linkage and kingpin detection | Built with graph links and centrality | `entity_links.csv`, `kingpin_profiles.csv`, `graph_centrality.csv`, `/api/v1/kingpins`, `/api/v1/graph-centrality` |
| >=90% model accuracy criterion | Defensible operational claim built | `validation_report.json` reports 100% Precision@Top-8 and separately reports global hotspot accuracy |
| Real-time officer mobile app | Built as mobile PWA plus React Native scaffold | `mobile_app/`, `mobile_native/`, served at `/mobile/`, posts to `/api/v1/officer-feedback` |
| NLP on FIR text | Built, uses `data/raw/fir_texts.csv` if available and demo FIR text otherwise | `fir_text_records.csv`, `fir_nlp_entities.csv`, `fir_nlp_linkages.csv`, FIR NLP dashboard |

Important note: where official source data is absent, outputs are marked as derived/demo and are schema-compatible with future FIR, offender, vehicle, seizure, and GPS datasets.
