const alertsEl = document.querySelector("#alerts");
const summaryEl = document.querySelector("#summary");
const template = document.querySelector("#alertTemplate");
const bandFilter = document.querySelector("#bandFilter");
const districtFilter = document.querySelector("#districtFilter");
const refreshBtn = document.querySelector("#refreshBtn");

let alerts = [];

async function fetchAlerts() {
  const response = await fetch("/api/v1/alerts/today?limit=100");
  alerts = await response.json();
  render();
}

function metric(label, value) {
  return `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`;
}

function renderSummary(items) {
  const critical = items.filter((a) => a.risk_band === "Critical").length;
  const high = items.filter((a) => a.risk_band === "High").length;
  summaryEl.innerHTML = [
    metric("Alerts", items.length),
    metric("Critical", critical),
    metric("High", high),
  ].join("");
}

function render() {
  const band = bandFilter.value;
  const district = districtFilter.value.trim().toLowerCase();
  const filtered = alerts.filter((alert) => {
    const bandOk = !band || alert.risk_band === band;
    const districtOk = !district || String(alert.district || "").toLowerCase().includes(district);
    return bandOk && districtOk;
  });

  renderSummary(filtered);
  alertsEl.innerHTML = "";
  filtered.slice(0, 50).forEach((alert) => {
    const node = template.content.cloneNode(true);
    node.querySelector("h2").textContent = alert.entity_id || "Unknown outlet";
    node.querySelector(".vendor").textContent = alert.vendor_name || "Unknown vendor";
    node.querySelector(".score").textContent = `${Math.round(alert.risk_score || 0)}`;
    node.querySelector(".activity").textContent = alert.probable_activity || "Risk signal detected";
    node.querySelector(".district").textContent = alert.district || "Unknown";
    node.querySelector(".route").textContent = alert.route_name || "Pending route data";
    node.querySelector(".offender").textContent = alert.linked_offender_id || "Pending FIR data";
    node.querySelector(".checkpost").textContent = alert.checkpost_name || "Pending";
    node.querySelector(".action").textContent = alert.recommended_action || "Inspect and update outcome";
    node.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const formEl = event.currentTarget;
      const form = new FormData(formEl);
      const outcome = form.get("outcome");
      if (!outcome) return;
      await fetch("/api/v1/officer-feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          alert_id: alert.alert_id,
          officer_id: "FIELD-DEMO",
          action_taken: "Mobile inspection update",
          outcome,
          notes: form.get("notes") || "",
        }),
      });
      formEl.reset();
    });
    alertsEl.appendChild(node);
  });
}

bandFilter.addEventListener("change", render);
districtFilter.addEventListener("input", render);
refreshBtn.addEventListener("click", fetchAlerts);

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/mobile/service-worker.js").catch(() => {});
}

fetchAlerts();
