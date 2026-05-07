const API_BASE = import.meta.env.VITE_API_BASE || window.location.origin;

async function request(path) {
  const response = await fetch(`${API_BASE}${path}`);
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return response.json();
}

export const api = {
  overview: () => request("/api/v1/dashboard/overview"),
  dailyBriefing: () => request("/api/v1/dashboard/daily-briefing"),
  alerts: (limit = 100) => request(`/api/v1/alerts/today?limit=${limit}`),
  raidPlan: (limit = 100) => request(`/api/v1/alerts/raid-plan?limit=${limit}`),
  outlets: (limit = 250) => request(`/api/v1/risk/outlets?limit=${limit}`),
  districts: () => request("/api/v1/risk/stations?limit=50"),
  hotspots: () => request("/api/v1/risk/hotspots"),
  routes: () => request("/api/v1/risk/routes"),
  checkposts: () => request("/api/v1/risk/checkposts"),
  vehicles: () => request("/api/v1/risk/vehicles"),
  seizureRoutes: () => request("/api/v1/risk/seizure-routes"),
  storagePoints: () => request("/api/v1/risk/storage-points"),
  cases: () => request("/api/v1/risk/cases?limit=250"),
  offenders: () => request("/api/v1/repeat-offenders?limit=100"),
  kingpins: () => request("/api/v1/kingpins?limit=100"),
  entityLinks: () => request("/api/v1/entity-links?limit=400"),
  graphCentrality: () => request("/api/v1/graph-centrality?limit=100"),
  firEntities: () => request("/api/v1/fir-nlp/entities?limit=300"),
  firLinks: () => request("/api/v1/fir-nlp/linkages?limit=300"),
  gisLayers: () => request("/api/v1/gis/layers"),
  productSummary: () => request("/api/v1/products/summary"),
  productCompliance: () => request("/api/v1/products/compliance?limit=150"),
  productExceptions: () => request("/api/v1/products/label-exceptions?limit=80"),
  feedbackLearning: () => request("/api/v1/pilot/feedback-learning"),
  auditLog: () => request("/api/v1/audit-log?limit=80"),
  roles: () => request("/api/v1/auth/roles"),
  login: async (payload) => {
    const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return response.json();
  },
  chat: async (payload) => {
    const response = await fetch(`${API_BASE}/api/v1/chat/message`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return response.json();
  },
  explain: (entityType, entityId) => request(`/api/v1/explain/${entityType}/${encodeURIComponent(entityId)}`),
  feedback: async (payload) => {
    const response = await fetch(`${API_BASE}/api/v1/officer-feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return response.json();
  },
};
