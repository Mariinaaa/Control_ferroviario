const $ = (id) => document.getElementById(id);

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

async function getJSON(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response.json();
}

const map = L.map("map").setView([40.2, -3.7], 6);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }).addTo(map);
const trainLayer = L.layerGroup().addTo(map);

function colorFor(delay) {
  if (delay >= 30) return "#d62828";
  if (delay >= 15) return "#f77f00";
  return "#2a9d8f";
}

async function refreshStatus() {
  const status = await getJSON("/api/status");
  const r = status.resumen;
  const kpis = [
    ["Trenes en circulación", r.total],
    ["Con retraso severo", r.delayed],
    ["% con retraso", `${r.delayed_pct} %`],
    ["Retraso medio", `${r.avg_delay} min`],
    ["Avisos oficiales", status.avisos_activos],
  ];
  $("kpis").replaceChildren(...kpis.map(([label, value]) => {
    const box = el("div", undefined, "kpi");
    box.append(el("strong", value), el("span", label));
    return box;
  }));
  $("updated").textContent = status.ultima_actualizacion
    ? "Actualizado: " + new Date(status.ultima_actualizacion).toLocaleTimeString("es-ES")
    : "Esperando primera ingesta…";
}

async function refreshTrains() {
  const data = await getJSON("/api/trains");
  trainLayer.clearLayers();
  for (const t of data.trains) {
    const popup = el("div");
    popup.append(
      el("strong", `Tren ${t.trainCode ?? t.id}`),
      el("div", `${t.product ?? ""}: ${t.origin ?? "?"} → ${t.destination ?? "?"}`),
      el("div", `Retraso: ${t.delay} min`),
      el("div", `Próxima parada: ${t.nextStation ?? "–"}`),
    );
    L.circleMarker([t.lat, t.lon], {
      radius: 6, color: colorFor(t.delay), fillColor: colorFor(t.delay), fillOpacity: 0.8,
    }).bindPopup(popup).addTo(trainLayer);
  }
}

async function refreshAnomalies() {
  const data = await getJSON("/api/anomalies");
  const list = $("anomalies");
  list.replaceChildren();
  if (!data.anomalies.length) list.append(el("li", "No hay anomalías activas."));
  for (const a of data.anomalies.slice(0, 15)) {
    list.append(el("li", a.mensaje, a.severidad));
  }
}

async function refreshAlerts() {
  const data = await getJSON("/api/alerts");
  const list = $("alerts");
  list.replaceChildren();
  if (!data.alerts.length) list.append(el("li", "Sin avisos oficiales en este momento."));
  for (const a of data.alerts.slice(0, 15)) list.append(el("li", a.text));
}

async function refreshBoard() {
  const hub = $("hub");
  const code = hub.value;
  if (!code) return;
  const data = await getJSON(`/api/stations/${encodeURIComponent(code)}/board`).catch(() => null);
  const body = $("board");
  body.replaceChildren();
  if (!data) {
    body.append(el("tr", "Sin datos de esta estación todavía."));
    return;
  }
  const head = el("tr");
  ["Tren", "Producto", "Destino", "Hora", "Retraso"].forEach((h) => head.append(el("th", h)));
  body.append(head);
  for (const d of data.departures.slice(0, 15)) {
    const row = el("tr");
    const time = d.plannedTime ? new Date(d.plannedTime).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }) : "–";
    [d.trainCode, d.product, d.destination, time, `${d.delay} min`].forEach((v) => row.append(el("td", v)));
    body.append(row);
  }
}

async function loadHubs() {
  const system = await getJSON("/api/system");
  $("hub").replaceChildren(...system.hub_stations.map((c) => el("option", c)));
  $("hub").addEventListener("change", refreshBoard);
}

async function refreshSystem() {
  const system = await getJSON("/api/system");
  $("system").textContent = JSON.stringify(system, null, 2);
}

$("chat").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question) return;
  const answer = $("answer");
  answer.replaceChildren(el("p", "Consultando…"));
  try {
    const data = await getJSON("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const nodes = data.answer.split("\n").map((line) => el("p", line));
    if (data.citations.length) {
      nodes.push(el("p", "Fuentes: " + data.citations.map((c) => `${c.seccion} (${c.fuente})`).join("; "), "cita"));
    }
    answer.replaceChildren(...nodes);
  } catch (err) {
    answer.replaceChildren(el("p", `Error: ${err.message}`));
  }
});

async function refreshAll() {
  const jobs = [refreshStatus, refreshTrains, refreshAnomalies, refreshAlerts, refreshBoard, refreshSystem];
  await Promise.allSettled(jobs.map((job) => job()));
}

loadHubs().then(refreshAll);
setInterval(refreshAll, 30000);
