/* BC Fire Watch — browser wiring to our FastAPI routes */

const ENDPOINTS = {
  headlines: "/stats/headlines",
  active: "/fires/active",
  compare: "/stats/compare",
  regions: "/regions/activity",
};

const CENTRES = [
  { id: "", label: "All regions" },
  { id: "2", label: "Coastal" },
  { id: "3", label: "Prince George" },
  { id: "4", label: "Northwest" },
  { id: "5", label: "Kamloops" },
  { id: "6", label: "Southeast" },
  { id: "7", label: "Cariboo" },
];

function fmtNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return Number(value).toLocaleString("en-CA", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  });
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${url} → ${res.status}: ${body}`);
  }
  return res.json();
}

function showError(err) {
  const el = document.getElementById("page-error");
  el.hidden = false;
  el.textContent = `Could not load data: ${err.message}`;
}

/** Small flame pin — size scales lightly with fire size so big fires stand out. */
function fireIcon(hectares) {
  const ha = Number(hectares) || 1;
  const size = Math.min(38, Math.max(24, Math.round(22 + Math.log10(ha + 1) * 5)));
  const flameSvg = `
    <svg viewBox="0 0 32 40" width="${size}" height="${size}" xmlns="http://www.w3.org/2000/svg">
      <path fill="#ff6a2b" stroke="#8b1a00" stroke-width="1.2"
        d="M16 2c2 6 6 8 6 14a6 6 0 1 1-12 0c0-3 1.5-5 3-7 1 3 3 5 3 5s2-4 0-12z"/>
      <path fill="#ffd166" opacity="0.95"
        d="M16 14c1.5 3 3 4.5 3 7a3 3 0 1 1-6 0c0-2 1-3 2-4.5 0.5 1.5 1 2.5 1 2.5s1-2.5 0-5z"/>
    </svg>`;
  return L.divIcon({
    className: "fire-marker-leaflet",
    html: `<div class="fire-marker">${flameSvg}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size],
    popupAnchor: [0, -size + 4],
  });
}

function loadMap(fires) {
  const map = L.map("map", { scrollWheelZoom: false }).setView([53.5, -125], 5);
  // Light OSM: place names, roads, and water are easy to read (no API key).
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 14,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  const empty = document.getElementById("map-empty");
  if (!fires.length) {
    empty.hidden = false;
    empty.textContent =
      "No active (non-Out) fires in the current extract — off-season is normal. Season chart still carries the story.";
    setTimeout(() => map.invalidateSize(), 50);
    return;
  }
  empty.hidden = true;

  const bounds = [];
  for (const fire of fires) {
    if (fire.latitude == null || fire.longitude == null) continue;
    const marker = L.marker([fire.latitude, fire.longitude], {
      icon: fireIcon(fire.hectares),
      title: fire.incident_name || fire.fire_number,
    }).addTo(map);
    marker.bindPopup(
      `<strong>${fire.incident_name || fire.fire_number}</strong><br>` +
        `${fire.status || ""} · ${fmtNumber(fire.hectares, 1)} ha<br>` +
        `${fire.fire_centre_name || ""}` +
        (fire.fire_url ? `<br><a href="${fire.fire_url}" target="_blank" rel="noopener">Incident page</a>` : "")
    );
    bounds.push([fire.latitude, fire.longitude]);
  }
  if (bounds.length) {
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: 7 });
  }
  setTimeout(() => map.invalidateSize(), 50);
}

function loadChart(rows) {
  const labels = rows.map((r) => String(r.season_year));
  const hectares = rows.map((r) => r.hectares_total || 0);
  const ctx = document.getElementById("season-chart");
  new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Hectares burned",
          data: hectares,
          backgroundColor: "rgba(255, 106, 43, 0.8)",
          borderColor: "#ff3b1f",
          borderWidth: 1,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => `${fmtNumber(ctx.parsed.y, 0)} ha`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: "#9bb5a6" },
        },
        y: {
          ticks: {
            color: "#9bb5a6",
            callback: (v) => fmtNumber(v, 0),
          },
          grid: { color: "rgba(232,240,234,0.08)" },
        },
      },
    },
  });
}

function fillCentreSelect() {
  const select = document.getElementById("centre-select");
  select.innerHTML = "";
  for (const c of CENTRES) {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.label;
    select.appendChild(opt);
  }
}

function renderRegions(rows) {
  const tbody = document.querySelector("#regions-table tbody");
  tbody.innerHTML = "";
  for (const row of rows) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${row.fire_centre_name}</td>
      <td>${fmtNumber(row.fires_7d)}</td>
      <td>${fmtNumber(row.hectares_7d, 1)}</td>
      <td>${fmtNumber(row.fires_30d)}</td>
      <td>${fmtNumber(row.hectares_30d, 1)}</td>
    `;
    tbody.appendChild(tr);
  }
  const meta = document.getElementById("regions-asof");
  if (rows[0]?.as_of) {
    meta.textContent = `Windows relative to dataset as-of ${rows[0].as_of} (not live clock).`;
  }
}

async function loadRegions(centreId) {
  const url = centreId
    ? `${ENDPOINTS.regions}?centre_id=${encodeURIComponent(centreId)}`
    : ENDPOINTS.regions;
  const rows = await fetchJson(url);
  renderRegions(rows);
}

async function boot() {
  fillCentreSelect();
  document.getElementById("centre-select").addEventListener("change", (e) => {
    loadRegions(e.target.value).catch(showError);
  });

  try {
    const [headlines, active, compare, regions] = await Promise.all([
      fetchJson(ENDPOINTS.headlines),
      fetchJson(ENDPOINTS.active),
      fetchJson(ENDPOINTS.compare),
      fetchJson(ENDPOINTS.regions),
    ]);

    document.getElementById("stat-active").textContent = fmtNumber(headlines.active_fires);
    document.getElementById("stat-hectares").textContent = fmtNumber(
      headlines.hectares_this_season,
      0
    );
    document.getElementById("stat-week").textContent = fmtNumber(headlines.fires_this_week);
    document.getElementById("stat-asof").textContent = headlines.as_of
      ? `Activity window as of ${headlines.as_of}`
      : "";
    document.getElementById("stat-season-year").textContent = headlines.season_year
      ? `Season ${headlines.season_year}`
      : "";

    loadMap(active);
    loadChart(compare);
    renderRegions(regions);
  } catch (err) {
    showError(err);
  }
}

boot();
