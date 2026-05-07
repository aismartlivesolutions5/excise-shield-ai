import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AlertTriangle,
  BarChart3,
  Car,
  CheckCircle2,
  ChevronDown,
  CircleDot,
  ClipboardList,
  Database,
  FileText,
  KeyRound,
  Map as MapIcon,
  MapPin,
  MessageSquare,
  Network,
  Package,
  RefreshCw,
  Route,
  Search,
  Shield,
  Store,
  Users,
} from "lucide-react";
import { api } from "./api";
import "./styles.css";

const navigation = [
  { id: "command", label: "Command", icon: BarChart3 },
  { id: "map", label: "Hotspots", icon: MapIcon },
  { id: "outlets", label: "Outlets", icon: Store },
  { id: "alerts", label: "Alerts", icon: AlertTriangle },
  { id: "planner", label: "Raid Planner", icon: ClipboardList },
  { id: "routes", label: "Routes", icon: Route },
  { id: "networks", label: "Networks", icon: Network },
  { id: "products", label: "Products", icon: Package },
  { id: "evidence", label: "Evidence", icon: CheckCircle2 },
  { id: "fir", label: "FIR NLP", icon: FileText },
  { id: "chat", label: "Copilot", icon: MessageSquare },
];

const pageIds = new Set(navigation.map((item) => item.id));

function pageFromHash() {
  const params = new URLSearchParams(window.location.search);
  const id = params.get("page") || window.location.hash.replace("#", "");
  return pageIds.has(id) ? id : "command";
}

function toNumber(value, fallback = 0) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function bandClass(band = "Low") {
  return `band band-${String(band).toLowerCase()}`;
}

function shortList(value, max = 2) {
  if (Array.isArray(value)) return value.slice(0, max).join(", ");
  if (typeof value === "string" && value.startsWith("[")) {
    try {
      const parsed = JSON.parse(value.replaceAll("'", '"'));
      return parsed.slice(0, max).join(", ");
    } catch {
      return value.slice(0, 80);
    }
  }
  return value || "Pending";
}

function vendorContext(data) {
  const context = new Map();
  const remember = (key, values) => {
    if (!key) return;
    const id = String(key);
    context.set(id, { ...(context.get(id) || {}), ...values });
  };

  (data.cases || []).forEach((row) => {
    remember(row.vendor_code, {
      vendor_name: row.vendor_name,
      lat: row.lat,
      lng: row.lng,
      route_name: row.route_name,
      offender_id: row.offender_id,
    });
  });
  (data.alerts || []).forEach((row) => {
    remember(row.entity_id, {
      vendor_name: row.vendor_name,
      lat: row.lat,
      lng: row.lng,
      route_name: row.route_name,
      offender_id: row.linked_offender_id,
    });
  });

  return context;
}

function enrichedOutlets(data) {
  const context = vendorContext(data);
  return (data.outlets || []).map((row) => {
    const extra = context.get(String(row.vendor_code)) || {};
    return {
      ...row,
      vendor_name: row.vendor_name || extra.vendor_name || `Vendor ${row.vendor_code}`,
      lat: row.lat || extra.lat,
      lng: row.lng || extra.lng,
      route_name: row.route_name || extra.route_name,
      offender_id: row.offender_id || extra.offender_id,
    };
  });
}

function useDashboardData(refreshKey) {
  const [state, setState] = useState({ loading: true, error: "", data: {} });

  useEffect(() => {
    let alive = true;
    async function load() {
      setState((current) => ({ ...current, loading: true, error: "" }));
      try {
        const [
          overview,
          dailyBriefing,
          alerts,
          raidPlan,
          outlets,
          districts,
          hotspots,
          routes,
          checkposts,
          vehicles,
          seizureRoutes,
          storagePoints,
          cases,
          offenders,
          kingpins,
          entityLinks,
          centrality,
          firEntities,
          firLinks,
          gisLayers,
          productSummary,
          productCompliance,
          productExceptions,
          feedbackLearning,
          auditLog,
        ] = await Promise.all([
          api.overview(),
          api.dailyBriefing(),
          api.alerts(),
          api.raidPlan(),
          api.outlets(),
          api.districts(),
          api.hotspots(),
          api.routes(),
          api.checkposts(),
          api.vehicles(),
          api.seizureRoutes(),
          api.storagePoints(),
          api.cases(),
          api.offenders(),
          api.kingpins(),
          api.entityLinks(),
          api.graphCentrality(),
          api.firEntities(),
          api.firLinks(),
          api.gisLayers(),
          api.productSummary(),
          api.productCompliance(),
          api.productExceptions(),
          api.feedbackLearning(),
          api.auditLog(),
        ]);
        if (alive) {
          setState({
            loading: false,
            error: "",
            data: {
              overview,
              dailyBriefing,
              alerts,
              raidPlan,
              outlets,
              districts,
              hotspots,
              routes,
              checkposts,
              vehicles,
              seizureRoutes,
              storagePoints,
              cases,
              offenders,
              kingpins,
              entityLinks,
              centrality,
              firEntities,
              firLinks,
              gisLayers,
              productSummary,
              productCompliance,
              productExceptions,
              feedbackLearning,
              auditLog,
            },
          });
        }
      } catch (error) {
        if (alive) setState({ loading: false, error: error.message, data: {} });
      }
    }
    load();
    return () => {
      alive = false;
    };
  }, [refreshKey]);

  return state;
}

function MetricCard({ label, value, helper, icon: Icon, tone = "blue" }) {
  return (
    <article className={`metric-card tone-${tone}`}>
      <div className="metric-icon">{Icon ? <Icon size={19} /> : <CircleDot size={18} />}</div>
      <div>
        <p>{label}</p>
        <strong>{value}</strong>
        {helper ? <span>{helper}</span> : null}
      </div>
    </article>
  );
}

function Section({ title, actions, children }) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

function DataTable({ columns, rows, limit = 8 }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((column) => <th key={column.key}>{column.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.slice(0, limit).map((row, index) => (
            <tr key={row.id || row.alert_id || row.case_id || row.vendor_code || row.offender_id || index}>
              {columns.map((column) => <td key={column.key}>{column.render ? column.render(row) : row[column.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BarList({ rows, labelKey, valueKey, max = 8 }) {
  const top = rows.slice(0, max);
  const maximum = Math.max(...top.map((row) => toNumber(row[valueKey])), 1);
  return (
    <div className="bar-list">
      {top.map((row, index) => {
        const value = toNumber(row[valueKey]);
        return (
          <div className="bar-row" key={`${row[labelKey]}-${index}`}>
            <div className="bar-label">
              <span>{row[labelKey]}</span>
              <strong>{value.toFixed(1)}</strong>
            </div>
            <div className="bar-track"><span style={{ width: `${Math.max(4, (value / maximum) * 100)}%` }} /></div>
          </div>
        );
      })}
    </div>
  );
}

function collectFeatureCoords(feature) {
  const geometry = feature?.geometry;
  if (!geometry) return [];
  if (geometry.type === "Point") return [geometry.coordinates];
  if (geometry.type === "LineString") return geometry.coordinates || [];
  if (geometry.type === "Polygon") return (geometry.coordinates || []).flat();
  return [];
}

function mapBounds(outlets, features) {
  const coords = [
    ...outlets.map((item) => [Number(item.lng), Number(item.lat)]),
    ...features.flatMap(collectFeatureCoords),
  ].filter(([lng, lat]) => Number.isFinite(lng) && Number.isFinite(lat));

  if (!coords.length) {
    return { lngMin: 76, lngMax: 85, latMin: 12, latMax: 20 };
  }

  const lngValues = coords.map(([lng]) => lng);
  const latValues = coords.map(([, lat]) => lat);
  const lngPad = 0.25;
  const latPad = 0.25;
  return {
    lngMin: Math.min(...lngValues) - lngPad,
    lngMax: Math.max(...lngValues) + lngPad,
    latMin: Math.min(...latValues) - latPad,
    latMax: Math.max(...latValues) + latPad,
  };
}

function projectCoord(coord, bounds) {
  const [lng, lat] = coord;
  return {
    x: ((Number(lng) - bounds.lngMin) / (bounds.lngMax - bounds.lngMin || 1)) * 1000,
    y: 620 - ((Number(lat) - bounds.latMin) / (bounds.latMax - bounds.latMin || 1)) * 620,
  };
}

function featurePath(feature, bounds) {
  const geometry = feature?.geometry;
  if (!geometry) return "";
  if (geometry.type === "LineString") {
    return (geometry.coordinates || []).map((coord, index) => {
      const point = projectCoord(coord, bounds);
      return `${index === 0 ? "M" : "L"}${point.x.toFixed(1)},${point.y.toFixed(1)}`;
    }).join(" ");
  }
  if (geometry.type === "Polygon") {
    const ring = geometry.coordinates?.[0] || [];
    return ring.map((coord, index) => {
      const point = projectCoord(coord, bounds);
      return `${index === 0 ? "M" : "L"}${point.x.toFixed(1)},${point.y.toFixed(1)}`;
    }).join(" ") + " Z";
  }
  return "";
}

function layerFeatures(data, layer) {
  return (data.gisLayers?.features || []).filter((feature) => feature.properties?.layer === layer);
}

function CommandPage({ data }) {
  const overview = data.overview || {};
  const briefing = data.dailyBriefing || {};
  const districts = data.districts || [];
  const routes = data.routes || [];
  const offenders = data.offenders || [];
  const hotspots = data.hotspots?.crime_hotspots || [];
  const critical = data.alerts?.filter((alert) => alert.risk_band === "Critical").length || 0;
  const feedback = data.feedbackLearning || {};
  const auditRows = data.auditLog || [];
  const modelValidation = briefing.model_validation || {};

  return (
    <div className="page-grid">
      <div className="metric-grid">
        <MetricCard label="Retailers Scored" value={overview.total_retailers || 0} icon={Store} helper="Licensed outlet risk register" />
        <MetricCard label="Critical Alerts" value={critical || overview.critical_alerts || 0} icon={AlertTriangle} tone="red" helper="Immediate inspection queue" />
        <MetricCard label="Routes Ranked" value={routes.length} icon={Route} tone="green" helper="Corridor and check-post watch" />
        <MetricCard label="Repeat Offenders" value={offenders.length} icon={Users} tone="purple" helper="FIR-ready linkage profiles" />
      </div>

      <div className="briefing-banner">
        <div>
          <span>{briefing.briefing_title || "Today: Daily Enforcement Risk Briefing"}</span>
          <strong>{briefing.live_status || "daily_batch_current"}</strong>
        </div>
        <div>
          <span>Top-K targeting</span>
          <strong>{modelValidation.top_k_targeting_precision == null ? "Pilot pending" : `${Math.round(toNumber(modelValidation.top_k_targeting_precision) * 100)}%`}</strong>
        </div>
        <div>
          <span>Confirmed accuracy</span>
          <strong>Needs pilot labels</strong>
        </div>
      </div>

      <div className="two-col">
        <Section title="Today: 10 High-Risk Locations">
          <DataTable
            rows={briefing.top_locations || []}
            limit={10}
            columns={[
              { key: "location", label: "Location" },
              { key: "district", label: "District" },
              { key: "probable_activity", label: "Likely Activity" },
              { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
              { key: "reason", label: "Why", render: (row) => String(row.reason || "").slice(0, 58) },
            ]}
          />
        </Section>
        <Section title="Today: 5 Shops for Urgent Inspection">
          <DataTable
            rows={briefing.urgent_shops || []}
            limit={5}
            columns={[
              { key: "vendor_code", label: "Vendor" },
              { key: "vendor_name", label: "Name", render: (row) => String(row.vendor_name || "").slice(0, 28) },
              { key: "district", label: "District" },
              { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
              { key: "recommended_action", label: "Action", render: (row) => String(row.recommended_action || "").slice(0, 58) },
            ]}
          />
        </Section>
      </div>

      <div className="two-col">
        <Section title="District Risk Ranking">
          <BarList rows={districts} labelKey="district" valueKey="risk_score" max={10} />
        </Section>
        <Section title="Crime Hotspot Signals">
          <DataTable
            rows={hotspots}
            columns={[
              { key: "crime_type", label: "Type" },
              { key: "hotspot_score", label: "Score", render: (row) => toNumber(row.hotspot_score).toFixed(1) },
              { key: "trend_direction", label: "Trend" },
              { key: "ml_probability", label: "ML Prob", render: (row) => `${Math.round(toNumber(row.ml_probability) * 100)}%` },
            ]}
          />
        </Section>
      </div>

      <Section title="Highest Priority Alerts">
        <AlertCards alerts={(data.alerts || []).slice(0, 6)} compact />
      </Section>

      <div className="two-col">
        <Section title="Pilot Feedback Learning">
          <div className="learning-grid">
            <div className="learning-stat">
              <Database size={18} />
              <span>Pilot Outcomes</span>
              <strong>{feedback.feedback_count || 0}</strong>
              <small>{feedback.source_status || "Awaiting field outcomes"}</small>
            </div>
            <div className="learning-stat green">
              <CheckCircle2 size={18} />
              <span>Seizure Rate</span>
              <strong>{Math.round(toNumber(feedback.seizure_rate) * 100)}%</strong>
              <small>Raid outcomes marked seizure found</small>
            </div>
          </div>
          <p className="note-line">{feedback.recommendation || "Submit raid outcomes from alert cards to recalibrate future risk thresholds."}</p>
        </Section>
        <Section title="Recent Audit Trail">
          <DataTable
            rows={auditRows}
            limit={6}
            columns={[
              { key: "timestamp", label: "Time", render: (row) => String(row.timestamp || "").slice(0, 19).replace("T", " ") },
              { key: "actor", label: "Actor" },
              { key: "action", label: "Action" },
              { key: "entity_id", label: "Entity" },
            ]}
          />
        </Section>
      </div>
    </div>
  );
}

function HotspotPage({ data }) {
  const outlets = enrichedOutlets(data).filter((item) => item.lat && item.lng);
  const features = data.gisLayers?.features || [];
  const bounds = mapBounds(outlets, features);
  const stateOutline = layerFeatures(data, "state_outline").slice(0, 1);
  const districtZones = layerFeatures(data, "district_zone");
  const stationZones = layerFeatures(data, "station_zone").slice(0, 28);
  const routes = layerFeatures(data, "route_polyline");
  const checkposts = layerFeatures(data, "checkpost");
  const storagePoints = layerFeatures(data, "storage_point").slice(0, 42);
  const top = outlets.slice(0, 190);

  return (
    <div className="page-grid">
      <Section title="Geospatial Hotspot View">
        <div className="map-panel">
          <div className="map-canvas" aria-label="AP enforcement GIS map">
            <svg className="map-gis" viewBox="0 0 1000 620" role="img" aria-label="District zones, station zones, routes, check-posts, storage points, and outlet risk">
              {stateOutline.map((feature, index) => (
                <path key={`outline-${index}`} className="map-state-outline" d={featurePath(feature, bounds)} />
              ))}
              {districtZones.map((feature, index) => (
                <path
                  key={`district-${feature.properties?.district || index}`}
                  className={`map-district-zone zone-${String(feature.properties?.risk_band || "low").toLowerCase()}`}
                  d={featurePath(feature, bounds)}
                >
                  <title>{feature.properties?.district} district zone</title>
                </path>
              ))}
              {stationZones.map((feature, index) => (
                <path key={`station-${feature.properties?.station_name || index}`} className="map-station-zone" d={featurePath(feature, bounds)}>
                  <title>{feature.properties?.station_name} station zone</title>
                </path>
              ))}
              {routes.map((feature, index) => (
                <path
                  key={`route-${feature.properties?.route_id || index}`}
                  className={`map-route-line route-${String(feature.properties?.risk_band || "high").toLowerCase()}`}
                  d={featurePath(feature, bounds)}
                >
                  <title>{feature.properties?.route_name}</title>
                </path>
              ))}
              {checkposts.map((feature, index) => {
                const point = projectCoord(feature.geometry.coordinates, bounds);
                return (
                  <g key={`checkpost-${feature.properties?.checkpost_name || index}`}>
                    <circle className="map-checkpost" cx={point.x} cy={point.y} r="8" />
                    <title>{feature.properties?.checkpost_name}</title>
                  </g>
                );
              })}
              {storagePoints.map((feature, index) => {
                const point = projectCoord(feature.geometry.coordinates, bounds);
                return (
                  <g key={`storage-${feature.properties?.storage_point_id || index}`}>
                    <rect className="map-storage" x={point.x - 5} y={point.y - 5} width="10" height="10" rx="2" />
                    <title>{feature.properties?.storage_point_id}</title>
                  </g>
                );
              })}
            </svg>
            {top.map((item) => {
              const point = projectCoord([Number(item.lng), Number(item.lat)], bounds);
              return (
                <span
                  className={`map-dot dot-${String(item.risk_band).toLowerCase()}`}
                  key={item.vendor_code}
                  style={{ left: `${point.x / 10}%`, top: `${point.y / 6.2}%` }}
                  title={`${item.vendor_code} ${item.district} ${item.risk_score}`}
                />
              );
            })}
          </div>
          <div className="map-legend">
            {["Critical", "High", "Medium", "Low"].map((band) => <span key={band}><i className={`legend-dot dot-${band.toLowerCase()}`} />{band}</span>)}
            <span><i className="legend-line" />Route</span>
            <span><i className="legend-checkpost" />Check-post</span>
            <span><i className="legend-storage" />Storage</span>
          </div>
          <p className="note-line">GIS layers are generated from supplied outlet, case, and route coordinates; official AP district and station shapefiles can replace this layer through the `/api/v1/gis/layers` contract.</p>
        </div>
      </Section>
      <div className="two-col">
        <Section title="Top Outlet Locations">
          <DataTable
            rows={top}
            columns={[
              { key: "vendor_code", label: "Vendor" },
              { key: "district", label: "District" },
              { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
              { key: "risk_band", label: "Band", render: (row) => <span className={bandClass(row.risk_band)}>{row.risk_band}</span> },
            ]}
          />
        </Section>
        <Section title="GIS Layer Inventory">
          <DataTable
            rows={[
              { layer: "District zones", count: districtZones.length, source: data.gisLayers?.source_status || "pending" },
              { layer: "Station zones", count: stationZones.length, source: "case-location coordinates" },
              { layer: "Route polylines", count: routes.length, source: "seizure start-mid-end points" },
              { layer: "Check-posts", count: checkposts.length, source: "route seizure coordinates" },
              { layer: "Storage points", count: storagePoints.length, source: "case storage linkage" },
            ]}
            columns={[
              { key: "layer", label: "Layer" },
              { key: "count", label: "Count" },
              { key: "source", label: "Source", render: (row) => String(row.source).slice(0, 52) },
            ]}
          />
        </Section>
      </div>
    </div>
  );
}

function OutletPage({ data }) {
  const [query, setQuery] = useState("");
  const rows = useMemo(() => {
    const term = query.toLowerCase();
    return enrichedOutlets(data).filter((row) => {
      return !term || String(row.vendor_code).includes(term) || String(row.vendor_name || "").toLowerCase().includes(term) || String(row.district || "").toLowerCase().includes(term);
    });
  }, [data, query]);

  return (
    <div className="page-grid">
      <Section
        title="Outlet Risk Register"
        actions={<SearchBox value={query} onChange={setQuery} placeholder="Search vendor, district" />}
      >
        <DataTable
          rows={rows}
          limit={14}
          columns={[
            { key: "vendor_code", label: "Vendor" },
            { key: "vendor_name", label: "Name", render: (row) => String(row.vendor_name || "").slice(0, 34) },
            { key: "district", label: "District" },
            { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
            { key: "risk_band", label: "Band", render: (row) => <span className={bandClass(row.risk_band)}>{row.risk_band}</span> },
            { key: "recommended_action", label: "Action", render: (row) => String(row.recommended_action || "").slice(0, 56) },
          ]}
        />
      </Section>
    </div>
  );
}

function SearchBox({ value, onChange, placeholder }) {
  return (
    <label className="search-box">
      <Search size={16} />
      <input value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} />
    </label>
  );
}

function AlertCards({ alerts, compact = false }) {
  async function submit(alert, outcome) {
    await api.feedback({
      alert_id: alert.alert_id,
      officer_id: "REACT-DASHBOARD",
      action_taken: "Dashboard update",
      outcome,
      notes: "",
    });
  }

  return (
    <div className={compact ? "alert-grid compact" : "alert-grid"}>
      {alerts.map((alert) => (
        <article className="alert-card" key={alert.alert_id}>
          <div className="alert-head">
            <div>
              <p>{alert.vendor_name || "Unknown vendor"}</p>
              <h3>{alert.entity_id}</h3>
            </div>
            <strong>{Math.round(toNumber(alert.risk_score))}</strong>
          </div>
          <p className="activity">{alert.probable_activity}</p>
          <div className="alert-meta">
            <span>{alert.district}</span>
            <span>{alert.route_name || "Route pending"}</span>
            <span>{alert.linked_offender_id || "FIR pending"}</span>
          </div>
          {!compact ? (
            <div className="button-row">
              <button type="button" onClick={() => submit(alert, "Seizure Found")}>Seizure</button>
              <button type="button" className="secondary" onClick={() => submit(alert, "Clean Inspection")}>Clean</button>
            </div>
          ) : null}
        </article>
      ))}
    </div>
  );
}

function AlertsPage({ data }) {
  const [band, setBand] = useState("Critical");
  const alerts = (data.alerts || []).filter((alert) => !band || alert.risk_band === band);
  return (
    <div className="page-grid">
      <Section title="Daily Alert Queue" actions={<Segmented value={band} onChange={setBand} options={["Critical", "High", "Medium", ""]} labels={{ "": "All" }} />}>
        <AlertCards alerts={alerts.slice(0, 30)} />
      </Section>
    </div>
  );
}

function PlannerPage({ data }) {
  const raidPlan = data.raidPlan || {};
  const plans = raidPlan.plans || [];
  const stationSummary = raidPlan.station_summary || [];
  const critical = plans.filter((plan) => plan.risk_band === "Critical").length;

  return (
    <div className="page-grid">
      <div className="metric-grid">
        <MetricCard label="Today's Targets" value={raidPlan.plan_count || plans.length} icon={ClipboardList} helper="Ranked inspection and raid plan" />
        <MetricCard label="Critical Targets" value={critical} icon={AlertTriangle} tone="red" helper="Immediate field action" />
        <MetricCard label="Stations Covered" value={stationSummary.length} icon={Shield} tone="green" helper="Station-wise deployment view" />
        <MetricCard label="Route-linked Plans" value={plans.filter((plan) => plan.route_id).length} icon={Route} tone="purple" helper="Corridor and check-post aligned" />
      </div>

      <Section title="Daily Raid Planner">
        <DataTable
          rows={plans}
          limit={14}
          columns={[
            { key: "priority_rank", label: "Rank" },
            { key: "station_name", label: "Station" },
            { key: "district", label: "District" },
            { key: "entity_id", label: "Target" },
            { key: "expected_crime_type", label: "Expected" },
            { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
            { key: "risk_band", label: "Band", render: (row) => <span className={bandClass(row.risk_band)}>{row.risk_band}</span> },
            { key: "recommended_action", label: "Action", render: (row) => String(row.recommended_action || "").slice(0, 84) },
          ]}
        />
      </Section>

      <div className="two-col">
        <Section title="Station Deployment Summary">
          <DataTable
            rows={stationSummary}
            limit={10}
            columns={[
              { key: "station_name", label: "Station" },
              { key: "district", label: "District" },
              { key: "plan_count", label: "Targets" },
              { key: "critical_count", label: "Critical" },
              { key: "top_risk_score", label: "Top Score", render: (row) => toNumber(row.top_risk_score).toFixed(1) },
            ]}
          />
        </Section>
        <Section title="Field Evidence Snapshot">
          <div className="evidence-list">
            {plans.slice(0, 5).map((plan) => (
              <article className="evidence-card" key={plan.plan_id}>
                <div>
                  <strong>{plan.priority_rank}. {plan.entity_id}</strong>
                  <span>{plan.station_name} · {plan.time_band || "Timing pending"}</span>
                </div>
                <p>{shortList(plan.evidence, 3)}</p>
                <small>{plan.route_name || "Route pending"} · {plan.linked_offender_id || "Offender pending"} · {plan.linked_kingpin_id || "Kingpin pending"}</small>
              </article>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
}

function Segmented({ value, onChange, options, labels = {} }) {
  return (
    <div className="segmented">
      {options.map((option) => (
        <button key={option || "all"} type="button" className={value === option ? "active" : ""} onClick={() => onChange(option)}>
          {labels[option] || option}
        </button>
      ))}
    </div>
  );
}

function RoutesPage({ data }) {
  return (
    <div className="page-grid">
      <div className="metric-grid">
        <MetricCard label="Routes" value={(data.routes || []).length} icon={Route} />
        <MetricCard label="Vehicles" value={(data.vehicles || []).length} icon={Car} tone="green" />
        <MetricCard label="Seizure Events" value={(data.seizureRoutes || []).length} icon={Shield} tone="red" />
        <MetricCard label="Cases" value={(data.cases || []).length} icon={FileText} tone="purple" />
      </div>
      <div className="two-col">
        <Section title="Route Risk Watchlist">
          <DataTable
            rows={data.routes || []}
            limit={8}
            columns={[
              { key: "route_name", label: "Route" },
              { key: "top_crime_type", label: "Crime" },
              { key: "route_risk_score", label: "Score", render: (row) => toNumber(row.route_risk_score).toFixed(1) },
              { key: "risk_band", label: "Band", render: (row) => <span className={bandClass(row.risk_band)}>{row.risk_band}</span> },
            ]}
          />
        </Section>
        <Section title="Vehicle Seizure Tracking">
          <DataTable
            rows={data.vehicles || []}
            limit={8}
            columns={[
              { key: "vehicle_reg_no", label: "Vehicle" },
              { key: "vehicle_type", label: "Type" },
              { key: "top_crime_type", label: "Crime" },
              { key: "vehicle_risk_score", label: "Score", render: (row) => toNumber(row.vehicle_risk_score).toFixed(1) },
            ]}
          />
        </Section>
      </div>
      <Section title="Recent Seizure Route Events">
        <DataTable
          rows={data.seizureRoutes || []}
          limit={10}
          columns={[
            { key: "case_id", label: "Case" },
            { key: "vehicle_reg_no", label: "Vehicle" },
            { key: "route_name", label: "Route", render: (row) => String(row.route_name || "").slice(0, 36) },
            { key: "checkpost_name", label: "Check Post", render: (row) => String(row.checkpost_name || "").slice(0, 28) },
            { key: "seizure_quantity_litres", label: "Litres" },
          ]}
        />
      </Section>
    </div>
  );
}

function LinkageGraph({ links = [] }) {
  const topLinks = links.slice(0, 80);
  const nodeMap = new Map();
  topLinks.forEach((link) => {
    nodeMap.set(`${link.source_type}:${link.source_id}`, { id: link.source_id, type: link.source_type });
    nodeMap.set(`${link.target_type}:${link.target_id}`, { id: link.target_id, type: link.target_type });
  });
  const nodes = Array.from(nodeMap.values()).slice(0, 70);
  const lanes = ["Kingpin", "Family", "Offender", "Vehicle", "Case", "Route", "CheckPost", "StoragePoint"];
  const grouped = lanes.reduce((acc, lane) => ({ ...acc, [lane]: [] }), {});
  nodes.forEach((node) => {
    const lane = grouped[node.type] ? node.type : "Case";
    grouped[lane].push(node);
  });
  const positions = new Map();
  lanes.forEach((lane, laneIndex) => {
    const items = grouped[lane] || [];
    items.forEach((node, index) => {
      positions.set(`${node.type}:${node.id}`, {
        x: 70 + laneIndex * 128,
        y: 58 + index * Math.max(26, 360 / Math.max(items.length, 1)),
      });
    });
  });

  return (
    <div className="graph-shell">
      <svg viewBox="0 0 1040 470" role="img" aria-label="Offender route kingpin linkage graph">
        {lanes.map((lane, index) => <text className="graph-lane" x={70 + index * 128} y="24" key={lane}>{lane}</text>)}
        {topLinks.map((link, index) => {
          const from = positions.get(`${link.source_type}:${link.source_id}`);
          const to = positions.get(`${link.target_type}:${link.target_id}`);
          if (!from || !to) return null;
          return <line key={`${link.source_id}-${link.target_id}-${index}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className="graph-edge" />;
        })}
        {nodes.map((node) => {
          const pos = positions.get(`${node.type}:${node.id}`);
          if (!pos) return null;
          return (
            <g key={`${node.type}:${node.id}`}>
              <circle className={`graph-node node-${String(node.type).toLowerCase()}`} cx={pos.x} cy={pos.y} r="9" />
              <text className="graph-label" x={pos.x + 13} y={pos.y + 4}>{String(node.id).slice(0, 18)}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function NetworksPage({ data }) {
  return (
    <div className="page-grid">
      <Section title="Kingpin & Linkage Graph">
        <LinkageGraph links={data.entityLinks || []} />
      </Section>
      <div className="two-col">
        <Section title="Repeat Offenders">
          <DataTable
            rows={data.offenders || []}
            limit={10}
            columns={[
              { key: "offender_id", label: "Offender" },
              { key: "offender_name", label: "Name" },
              { key: "kingpin_id", label: "Kingpin" },
              { key: "repeat_score", label: "Score", render: (row) => toNumber(row.repeat_score).toFixed(1) },
            ]}
          />
        </Section>
        <Section title="Kingpin Centrality">
          <DataTable
            rows={data.kingpins || []}
            limit={10}
            columns={[
              { key: "kingpin_id", label: "Kingpin" },
              { key: "linked_offenders", label: "Offenders" },
              { key: "linked_cases", label: "Cases" },
              { key: "centrality_score", label: "Score", render: (row) => toNumber(row.centrality_score).toFixed(1) },
            ]}
          />
        </Section>
      </div>
      <Section title="Graph Centrality Nodes">
        <DataTable
          rows={data.centrality || []}
          limit={12}
          columns={[
            { key: "entity_type", label: "Type" },
            { key: "entity_id", label: "Entity" },
            { key: "linked_degree", label: "Links" },
            { key: "network_priority_score", label: "Priority" },
          ]}
        />
      </Section>
    </div>
  );
}

function ProductsPage({ data }) {
  const summary = data.productSummary || {};
  const products = data.productCompliance || [];
  const exceptions = data.productExceptions || [];
  const critical = products.filter((row) => ["Critical", "High"].includes(row.risk_band)).length;

  return (
    <div className="page-grid">
      <div className="metric-grid">
        <MetricCard label="Products Scanned" value={summary.products_scanned || products.length} icon={Package} helper="Brand master matched with label approvals" />
        <MetricCard label="Approval Missing" value={summary.approval_not_found || 0} icon={AlertTriangle} tone="red" helper="Needs label verification" />
        <MetricCard label="Matched Labels" value={summary.matched_approval || 0} icon={CheckCircle2} tone="green" helper="Approval reference found" />
        <MetricCard label="High Product Risk" value={summary.critical_or_high || critical} icon={Shield} tone="purple" helper="Priority product intelligence" />
      </div>

      <Section title="Label Approval Mismatch Watchlist">
        <DataTable
          rows={products}
          limit={14}
          columns={[
            { key: "product_code", label: "Product" },
            { key: "brand_name", label: "Brand", render: (row) => String(row.brand_name || "").slice(0, 42) },
            { key: "size_ml", label: "Size" },
            { key: "approval_status", label: "Approval" },
            { key: "product_risk_score", label: "Score", render: (row) => toNumber(row.product_risk_score).toFixed(1) },
            { key: "risk_band", label: "Band", render: (row) => <span className={bandClass(row.risk_band)}>{row.risk_band}</span> },
            { key: "recommended_action", label: "Action", render: (row) => String(row.recommended_action || "").slice(0, 68) },
          ]}
        />
      </Section>

      <div className="two-col">
        <Section title="Approved Labels Not Found in Brand Master">
          <DataTable
            rows={exceptions}
            limit={8}
            columns={[
              { key: "application_no", label: "Application" },
              { key: "brand_name", label: "Brand", render: (row) => String(row.brand_name || "").slice(0, 34) },
              { key: "label_type", label: "Type" },
              { key: "exception_type", label: "Exception", render: (row) => String(row.exception_type || "").slice(0, 48) },
            ]}
          />
        </Section>
        <Section title="Product Intelligence Status">
          <div className="status-stack">
            <div className="status-row">
              <Package size={18} />
              <div>
                <strong>Brand/Label Master Match</strong>
                <span>{summary.source_status || "Run the score pipeline to generate product compliance outputs."}</span>
              </div>
            </div>
            <div className="status-row">
              <MapPin size={18} />
              <div>
                <strong>Seizure Product Matching</strong>
                <span>Ready for QR/barcode, label image, or seized-product scan feeds when official data is connected.</span>
              </div>
            </div>
          </div>
        </Section>
      </div>
    </div>
  );
}

function EvidencePage({ data }) {
  const candidates = useMemo(() => {
    const alertTargets = (data.alerts || []).slice(0, 35).map((alert) => ({
      type: "retailer",
      id: String(alert.entity_id),
      label: `Retailer ${alert.entity_id} · ${alert.district}`,
    }));
    const routeTargets = (data.routes || []).slice(0, 12).map((route) => ({
      type: "route",
      id: String(route.route_id),
      label: `Route ${route.route_id} · ${route.route_name}`,
    }));
    const offenderTargets = (data.offenders || []).slice(0, 12).map((offender) => ({
      type: "offender",
      id: String(offender.offender_id),
      label: `Offender ${offender.offender_id} · ${offender.offender_name}`,
    }));
    return [...alertTargets, ...routeTargets, ...offenderTargets].filter((item) => item.id && item.id !== "undefined");
  }, [data.alerts, data.routes, data.offenders]);

  const [selected, setSelected] = useState("");
  const [explanation, setExplanation] = useState(null);
  const [status, setStatus] = useState({ loading: false, error: "" });

  useEffect(() => {
    if (!selected && candidates.length) {
      setSelected(`${candidates[0].type}:${candidates[0].id}`);
    }
  }, [candidates, selected]);

  useEffect(() => {
    if (!selected) return;
    const [entityType, ...idParts] = selected.split(":");
    const entityId = idParts.join(":");
    let alive = true;

    async function loadExplanation() {
      setStatus({ loading: true, error: "" });
      try {
        const result = await api.explain(entityType, entityId);
        if (alive) {
          setExplanation(result);
          setStatus({ loading: false, error: "" });
        }
      } catch (error) {
        if (alive) {
          setExplanation(null);
          setStatus({ loading: false, error: error.message });
        }
      }
    }

    loadExplanation();
    return () => {
      alive = false;
    };
  }, [selected]);

  const [selectedType, selectedId] = selected ? [selected.split(":")[0], selected.split(":").slice(1).join(":")] : ["", ""];
  const linkedPlan = (data.raidPlan?.plans || []).find((plan) => {
    if (selectedType === "retailer") return String(plan.entity_id) === selectedId;
    if (selectedType === "route") return String(plan.route_id) === selectedId;
    if (selectedType === "offender") return String(plan.linked_offender_id) === selectedId;
    return false;
  });
  const signals = Object.entries(explanation?.raw_signals || {}).map(([signal, value]) => ({ signal, value: String(value) }));

  return (
    <div className="page-grid">
      <Section
        title="Evidence & Explainability"
        actions={
          <label className="select-box">
            <CheckCircle2 size={16} />
            <select value={selected} onChange={(event) => setSelected(event.target.value)}>
              {candidates.map((candidate) => (
                <option key={`${candidate.type}:${candidate.id}`} value={`${candidate.type}:${candidate.id}`}>
                  {candidate.label.slice(0, 92)}
                </option>
              ))}
            </select>
          </label>
        }
      >
        {status.loading ? <div className="state-card"><RefreshCw className="spin" />Loading explanation...</div> : null}
        {status.error ? <div className="state-card error"><AlertTriangle />Explanation unavailable: {status.error}</div> : null}
        {explanation ? (
          <div className="explain-grid">
            <article className="explain-summary">
              <span>{explanation.entity_type}</span>
              <h3>{explanation.entity_id}</h3>
              <div className="score-row">
                <strong>{toNumber(explanation.risk_score).toFixed(1)}</strong>
                <span className={bandClass(explanation.risk_band)}>{explanation.risk_band}</span>
              </div>
              <p>{explanation.recommended_action || linkedPlan?.recommended_action || "Review evidence and assign field action"}</p>
              {explanation.audit_note ? <small>{explanation.audit_note}</small> : null}
            </article>

            <div className="factor-list">
              {(explanation.factor_breakdown || []).map((factor) => (
                <article className="factor-card" key={factor.code}>
                  <strong>{factor.code}</strong>
                  <p>{factor.explanation}</p>
                </article>
              ))}
            </div>
          </div>
        ) : null}
      </Section>

      <div className="two-col">
        <Section title="Raw Signals">
          <DataTable
            rows={signals}
            limit={10}
            columns={[
              { key: "signal", label: "Signal" },
              { key: "value", label: "Value" },
            ]}
          />
        </Section>
        <Section title="Linked Field Plan">
          {linkedPlan ? (
            <div className="evidence-card large">
              <div>
                <strong>Priority {linkedPlan.priority_rank}: {linkedPlan.entity_id}</strong>
                <span>{linkedPlan.station_name} · {linkedPlan.expected_crime_type} · {linkedPlan.time_band || "Timing pending"}</span>
              </div>
              <p>{linkedPlan.recommended_action}</p>
              <ul>
                {(linkedPlan.evidence || []).slice(0, 5).map((item) => <li key={item}>{item}</li>)}
              </ul>
              <small>{linkedPlan.route_name || "Route pending"} · {linkedPlan.checkpost_name || "Check-post pending"} · {linkedPlan.linked_kingpin_id || "Kingpin pending"}</small>
            </div>
          ) : (
            <div className="state-card">No linked raid-plan row for this selected entity.</div>
          )}
        </Section>
      </div>
    </div>
  );
}

function FirPage({ data }) {
  const entityRows = data.firEntities || [];
  const counts = Object.entries(entityRows.reduce((acc, row) => {
    acc[row.entity_type] = (acc[row.entity_type] || 0) + 1;
    return acc;
  }, {})).map(([entity_type, count]) => ({ entity_type, count }));

  return (
    <div className="page-grid">
      <div className="metric-grid">
        <MetricCard label="Entities Extracted" value={entityRows.length} icon={FileText} />
        <MetricCard label="FIR Linkages" value={(data.firLinks || []).length} icon={Network} tone="purple" />
        <MetricCard label="Vehicles Mentioned" value={entityRows.filter((row) => row.entity_type === "Vehicle").length} icon={Car} tone="green" />
        <MetricCard label="Persons/NIC IDs" value={entityRows.filter((row) => ["Person", "NIC"].includes(row.entity_type)).length} icon={Users} tone="red" />
      </div>
      <div className="two-col">
        <Section title="Entity Extraction Summary">
          <BarList rows={counts} labelKey="entity_type" valueKey="count" max={10} />
        </Section>
        <Section title="Extracted FIR Entities">
          <DataTable
            rows={entityRows}
            limit={12}
            columns={[
              { key: "fir_id", label: "FIR" },
              { key: "entity_type", label: "Type" },
              { key: "entity_value", label: "Value" },
              { key: "confidence", label: "Conf", render: (row) => `${Math.round(toNumber(row.confidence) * 100)}%` },
            ]}
          />
        </Section>
      </div>
    </div>
  );
}

function ChatCard({ card }) {
  const rows = card.rows || [];
  const columnsByType = {
    locations: [
      { key: "location", label: "Location" },
      { key: "district", label: "District" },
      { key: "probable_activity", label: "Likely" },
      { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
    ],
    shops: [
      { key: "vendor_code", label: "Vendor" },
      { key: "vendor_name", label: "Name", render: (row) => String(row.vendor_name || "").slice(0, 30) },
      { key: "district", label: "District" },
      { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score).toFixed(1) },
    ],
    routes: [
      { key: "route_name", label: "Route", render: (row) => String(row.route_name || "").slice(0, 34) },
      { key: "risk_band", label: "Band" },
      { key: "risk_score", label: "Score", render: (row) => toNumber(row.risk_score || row.route_risk_score).toFixed(1) },
      { key: "probable_activity", label: "Likely", render: (row) => row.probable_activity || row.top_crime_type },
    ],
    offenders: [
      { key: "offender_id", label: "Offender" },
      { key: "offender_name", label: "Name" },
      { key: "kingpin_id", label: "Kingpin" },
      { key: "repeat_score", label: "Score", render: (row) => toNumber(row.repeat_score).toFixed(1) },
    ],
    products: [
      { key: "brand_name", label: "Brand", render: (row) => String(row.brand_name || "").slice(0, 34) },
      { key: "size_ml", label: "Size" },
      { key: "approval_status", label: "Approval" },
      { key: "product_risk_score", label: "Score", render: (row) => toNumber(row.product_risk_score).toFixed(1) },
    ],
    explanation: [
      { key: "code", label: "Factor" },
      { key: "explanation", label: "Explanation", render: (row) => String(row.explanation || "").slice(0, 92) },
    ],
  };
  const columns = columnsByType[card.type] || Object.keys(rows[0] || {}).slice(0, 4).map((key) => ({ key, label: key }));
  return (
    <article className="chat-card">
      <h3>{card.title}</h3>
      <DataTable rows={rows} columns={columns} limit={8} />
    </article>
  );
}

function ChatPage() {
  const starters = [
    "What are today's top 10 high-risk locations?",
    "Which 5 shops need urgent inspection?",
    "Why was vendor 1711900 flagged?",
    "Show repeat offenders linked to YSR",
    "Show label approval mismatch risks",
  ];
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: "Ask me about daily raid priorities, urgent shops, vendor risk explanations, routes, repeat offenders, kingpins, or suspicious products.",
      cards: [],
    },
  ]);
  const [input, setInput] = useState(starters[0]);
  const [sessionId, setSessionId] = useState("");
  const [status, setStatus] = useState({ loading: false, error: "" });

  async function send(text = input) {
    const message = text.trim();
    if (!message) return;
    setMessages((items) => [...items, { role: "user", content: message, cards: [] }]);
    setInput("");
    setStatus({ loading: true, error: "" });
    try {
      const response = await api.chat({
        message,
        officer_id: "REACT-DASHBOARD",
        session_id: sessionId || undefined,
      });
      setSessionId(response.session_id);
      setMessages((items) => [...items, { role: "assistant", content: response.answer, cards: response.cards || [], sources: response.sources || [] }]);
      setStatus({ loading: false, error: "" });
    } catch (error) {
      setStatus({ loading: false, error: error.message });
    }
  }

  return (
    <div className="page-grid">
      <Section title="Officer Copilot">
        <div className="chat-shell">
          <div className="suggestion-row">
            {starters.map((starter) => (
              <button type="button" key={starter} onClick={() => send(starter)}>{starter}</button>
            ))}
          </div>
          <div className="chat-messages">
            {messages.map((message, index) => (
              <div className={`chat-message ${message.role}`} key={`${message.role}-${index}`}>
                <p>{message.content}</p>
                {(message.sources || []).length ? <small>Sources: {message.sources.join(", ")}</small> : null}
                {(message.cards || []).map((card) => <ChatCard card={card} key={card.title} />)}
              </div>
            ))}
            {status.loading ? <div className="chat-message assistant"><p>Checking enforcement intelligence...</p></div> : null}
            {status.error ? <div className="chat-message assistant error"><p>{status.error}</p></div> : null}
          </div>
          <form className="chat-input" onSubmit={(event) => { event.preventDefault(); send(); }}>
            <input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Ask an operational question" />
            <button type="submit"><MessageSquare size={16} />Ask</button>
          </form>
        </div>
      </Section>
    </div>
  );
}

function OfficerAccessPanel({ officer, onLogin }) {
  const [roles, setRoles] = useState([]);
  const [form, setForm] = useState({ officer_id: "APEXCISE-DEMO", role: "station_officer", station: "State HQ" });
  const [status, setStatus] = useState({ loading: false, error: "" });

  useEffect(() => {
    let alive = true;
    api.roles()
      .then((items) => {
        if (alive) setRoles(items);
      })
      .catch(() => {
        if (alive) setRoles([]);
      });
    return () => {
      alive = false;
    };
  }, []);

  async function submit(event) {
    event.preventDefault();
    setStatus({ loading: true, error: "" });
    try {
      const result = await api.login(form);
      onLogin(result);
      setStatus({ loading: false, error: "" });
    } catch (error) {
      setStatus({ loading: false, error: error.message });
    }
  }

  return (
    <form className="access-panel" onSubmit={submit}>
      <div className="access-title">
        <KeyRound size={16} />
        <span>Officer Access</span>
      </div>
      <input
        value={form.officer_id}
        onChange={(event) => setForm({ ...form, officer_id: event.target.value })}
        aria-label="Officer ID"
      />
      <select value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value })} aria-label="Role">
        {(roles.length ? roles : [
          { role: "station_officer", label: "Station Officer" },
          { role: "district_supervisor", label: "District Supervisor" },
          { role: "state_analyst", label: "State Analyst" },
          { role: "admin", label: "System Admin" },
        ]).map((role) => <option value={role.role} key={role.role}>{role.label}</option>)}
      </select>
      <input
        value={form.station}
        onChange={(event) => setForm({ ...form, station: event.target.value })}
        aria-label="Station"
      />
      <button type="submit" disabled={status.loading}>{status.loading ? "Signing in..." : "Sign in"}</button>
      {officer ? <small>{officer.role_label} - {officer.station}</small> : <small>Demo role login writes to the audit trail.</small>}
      {status.error ? <small className="access-error">{status.error}</small> : null}
    </form>
  );
}

function App() {
  const [active, setActive] = useState(pageFromHash);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [officer, setOfficer] = useState(null);
  const { loading, error, data } = useDashboardData(refreshKey);

  const pageTitle = navigation.find((item) => item.id === active)?.label || "Command";

  useEffect(() => {
    function syncHash() {
      setActive(pageFromHash());
    }
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  function renderPage() {
    if (loading) return <div className="state-card"><RefreshCw className="spin" />Loading enforcement intelligence...</div>;
    if (error) return <div className="state-card error"><AlertTriangle />Backend unavailable: {error}</div>;
    if (active === "command") return <CommandPage data={data} />;
    if (active === "map") return <HotspotPage data={data} />;
    if (active === "outlets") return <OutletPage data={data} />;
    if (active === "alerts") return <AlertsPage data={data} />;
    if (active === "planner") return <PlannerPage data={data} />;
    if (active === "routes") return <RoutesPage data={data} />;
    if (active === "networks") return <NetworksPage data={data} />;
    if (active === "products") return <ProductsPage data={data} />;
    if (active === "evidence") return <EvidencePage data={data} />;
    if (active === "fir") return <FirPage data={data} />;
    if (active === "chat") return <ChatPage />;
    return null;
  }

  return (
    <div className="app-shell">
      <aside className={mobileOpen ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <div className="brand-mark"><Shield size={24} /></div>
          <div>
            <strong>ExciseShield AI</strong>
            <span>Enforcement Intelligence</span>
          </div>
        </div>
        <nav>
          {navigation.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={active === item.id ? "nav-item active" : "nav-item"}
                onClick={() => {
                  setActive(item.id);
                  window.history.replaceState(null, "", `?page=${item.id}`);
                  setMobileOpen(false);
                }}
              >
                <Icon size={18} />
                {item.label}
              </button>
            );
          })}
        </nav>
        <OfficerAccessPanel officer={officer} onLogin={setOfficer} />
        <a className="mobile-link" href="/mobile/" target="_blank" rel="noreferrer">Open Field App</a>
      </aside>

      <main className="main">
        <header className="topbar">
          <button className="menu-btn" type="button" onClick={() => setMobileOpen(!mobileOpen)}><ChevronDown size={20} /></button>
          <div>
            <p>Andhra Pradesh Prohibition & Excise Department</p>
            <h1>{pageTitle}</h1>
          </div>
          <button className="refresh" type="button" onClick={() => setRefreshKey((key) => key + 1)}>
            <RefreshCw size={16} />
            Refresh
          </button>
        </header>
        {renderPage()}
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
