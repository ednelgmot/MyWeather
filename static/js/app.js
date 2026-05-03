const $ = (sel) => document.querySelector(sel);

const statusEl = $("#status");
const btnUseLocation = $("#btnUseLocation");
const zipForm = $("#zipForm");
const zipInput = $("#zipInput");
const locationLine = $("#locationLine");
const updatedLine = $("#updatedLine");
const currentEl = $("#current");
const forecastEl = $("#forecast");

function setStatus(message, type = "info") {
  statusEl.textContent = message || "";
  statusEl.className = `status ${type}`;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatTemp(p) {
  if (p?.temperature == null || p?.temperatureUnit == null) return "";
  return `${p.temperature}°${p.temperatureUnit}`;
}

function renderCurrent(data) {
  const p = data?.current || {};
  const icon = p.icon
    ? `<img class="icon" alt="" src="${escapeHtml(p.icon)}" />`
    : "";
  const temp = formatTemp(p);
  const title = escapeHtml(p.shortForecast || "—");
  const wind =
    p.windSpeed && p.windDirection
      ? `${escapeHtml(p.windSpeed)} ${escapeHtml(p.windDirection)}`
      : "—";
  const precip =
    p.probabilityOfPrecipitation != null
      ? `${Math.round(p.probabilityOfPrecipitation)}%`
      : "—";

  currentEl.innerHTML = `
    <div class="currentTop">
      ${icon}
      <div class="currentText">
        <div class="temp">${escapeHtml(temp || "—")}</div>
        <div class="desc">${title}</div>
      </div>
    </div>
    <div class="meta">
      <div class="metaItem"><span class="metaKey">Wind</span><span class="metaVal">${wind}</span></div>
      <div class="metaItem"><span class="metaKey">Precip</span><span class="metaVal">${precip}</span></div>
    </div>
  `;
}

function renderForecast(data) {
  const periods = Array.isArray(data?.periods) ? data.periods : [];
  if (!periods.length) {
    forecastEl.innerHTML = `<div class="placeholder">No forecast periods returned.</div>`;
    return;
  }

  forecastEl.innerHTML = `
    <div class="periods">
      ${periods
        .slice(0, 10)
        .map((p) => {
          const name = escapeHtml(p.name || "—");
          const icon = p.icon
            ? `<img class="periodIcon" alt="" src="${escapeHtml(p.icon)}" />`
            : "";
          const temp = escapeHtml(formatTemp(p) || "—");
          const short = escapeHtml(p.shortForecast || "");
          return `
            <div class="period">
              <div class="periodMain">
                <div class="periodName">${name}</div>
                <div class="periodTemp">${temp}</div>
              </div>
              <div class="periodSub">
                ${icon}
                <div class="periodShort">${short}</div>
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderHeaderLines(data) {
  const name = data?.location?.name ? data.location.name : "";
  const lat = data?.location?.lat;
  const lon = data?.location?.lon;
  const fallbackCoords =
    typeof lat === "number" && typeof lon === "number"
      ? `${lat.toFixed(4)}, ${lon.toFixed(4)}`
      : "";

  locationLine.textContent = name || fallbackCoords || "";
  updatedLine.textContent = data?.updated ? `Updated: ${data.updated}` : "";
}

async function fetchWeather(payload) {
  setStatus("Loading weather…", "loading");
  btnUseLocation.disabled = true;

  try {
    const resp = await fetch("/api/weather", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json().catch(() => ({}));

    if (!resp.ok) {
      const msg = data?.error || `Request failed (${resp.status})`;
      setStatus(msg, "error");
      return;
    }

    setStatus("", "info");
    renderHeaderLines(data);
    renderCurrent(data);
    renderForecast(data);
  } catch (e) {
    setStatus(`Network error: ${e?.message || e}`, "error");
  } finally {
    btnUseLocation.disabled = false;
  }
}

function requestGeolocation() {
  if (!navigator.geolocation) {
    setStatus("Geolocation is not supported by this browser.", "error");
    return;
  }

  setStatus("Requesting your location…", "loading");
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude;
      const lon = pos.coords.longitude;
      fetchWeather({ lat, lon });
    },
    () => {
      setStatus("Location unavailable. Enter a ZIP code instead.", "info");
    },
    { enableHighAccuracy: false, timeout: 8000, maximumAge: 5 * 60 * 1000 }
  );
}

btnUseLocation.addEventListener("click", () => requestGeolocation());

zipForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const raw = (zipInput.value || "").trim();
  const digits = raw.replace(/\D/g, "");
  const zip5 = digits.slice(0, 5);
  if (zip5.length !== 5) {
    setStatus("Please enter a valid ZIP code (5 digits).", "error");
    zipInput.focus();
    return;
  }
  zipInput.value = zip5;
  fetchWeather({ zip: zip5 });
});

// Try automatically on page load, but keep the ZIP fallback visible.
requestGeolocation();

