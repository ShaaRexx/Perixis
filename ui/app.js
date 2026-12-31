const EQ_FREQS = ["32Hz", "64Hz", "125Hz", "250Hz", "500Hz", "1kHz", "2kHz", "4kHz", "8kHz", "16kHz"];
const EQ_PRESETS = {
  Flat: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  "Bass Boost": [6, 5, 4, 2, 0, 0, 0, 1, 2, 2],
  "FPS Ayak Sesi": [-2, -1, 0, 1, 2, 3, 5, 6, 4, 2],
  "Müzik / Sinema": [4, 3, 1, 0, -1, 0, 2, 3, 4, 3],
};

const ACCENT_OPTIONS = [
  { id: "neutral", label: "Varsayılan (Siyah / Beyaz)", dot: "linear-gradient(135deg, #111113 50%, #ffffff 50%)" },
  { id: "blue", label: "Mavi", dot: "#3b82f6" },
  { id: "purple", label: "Mor", dot: "#a855f7" },
  { id: "red", label: "Kırmızı", dot: "#ef4444" },
  { id: "green", label: "Yeşil", dot: "#22c55e" },
  { id: "orange", label: "Turuncu", dot: "#f97316" },
  { id: "teal", label: "Turkuaz", dot: "#14b8a6" },
];

const G733_COLORWAYS = [
  { id: "white", label: "Beyaz", swatch: "#f8fafc" },
  { id: "black", label: "Siyah", swatch: "#18181b" },
  { id: "blue", label: "Mavi", swatch: "#2563eb" },
  { id: "lilac", label: "Lila", swatch: "#c084fc" },
];

let devices = [];
let activeView = null;
let currentTheme = "dark";
let currentAccent = "neutral";
let currentG733Colorway = "white";
let toastTimer = null;
let batteryPollTimer = null;
let cachedBatteries = {};
let cachedG733Battery = null;
let cachedW1Battery = null;

function getDeviceAsset(deviceId, category) {
  const t = currentTheme === "light" ? "light" : "dark";
  const id = String(deviceId || "").toLowerCase();
  const devObj = devices.find((d) => d.id === deviceId) || {};
  const nameLow = String(devObj.name || "").toLowerCase();

  if (id === "logitech-g733") {
    const color = G733_COLORWAYS.find(c => c.id === currentG733Colorway)?.id || "white";
    return `assets/g733-${color}-${t}.jpg`;
  }
  if (id === "wraith-w1" || id.startsWith("wraith-w1-")) {
    return `assets/wraith-w1-${t}.jpg`;
  }
  if (id === "gamepower-kb") {
    return `assets/gamepower-kb-${t}.jpg`;
  }
  if (id === "asus-fusion-300") {
    return `assets/asus-fusion-300-${t}.jpg`;
  }
  // Multi-colorway studio 3D models (ATK Neptune N9, VXE R1/Mad R, Logitech G PRO X Superlight)
  if (typeof getColorwayAssetForDevice === "function") {
    const cwAsset = getColorwayAssetForDevice(devObj.id ? devObj : { id: deviceId, name: devObj.name || "" }, t);
    if (cwAsset) return cwAsset;
  }
  // Dedicated single-colorway Wraith / Esports studio 3D renders
  if (id.startsWith("atk-f1") || id === "atk-8k-wireless" || nameLow.includes("atk f1")) {
    return `assets/atk-f1-${t}.jpg`;
  }
  if (id.startsWith("scyrox-v8") || nameLow.includes("scyrox v8")) {
    return "assets/scyrox-v8-dark.jpg";
  }
  if (id.startsWith("wlmouse-beastx") || nameLow.includes("beast x")) {
    return `assets/wlmouse-beastx-${t}.jpg`;
  }

  const cat = category || devObj.category || "";
  if (cat === "headset") return `assets/studio-headset-${t}.jpg`;
  if (cat === "mouse") return `assets/studio-mouse-${t}.jpg`;
  if (cat === "keyboard") return `assets/studio-keyboard-${t}.jpg`;
  if (cat === "gamepad") return `assets/studio-gamepad-${t}.jpg`;
  return `assets/studio-headset-${t}.jpg`;
}

function refreshVisibleProductImages() {
  renderSidebar();
  document.querySelectorAll("img[data-device-img]").forEach((img) => {
    img.src = getDeviceAsset(img.dataset.deviceImg, img.dataset.deviceCat || "");
    img.style.display = "";
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(msg) {
  const el = document.getElementById("status-toast");
  el.textContent = (window.currentLang === "en" && window.translateTextToEn)
    ? window.translateTextToEn(String(msg ?? ""))
    : msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2200);
}

function applyThemeToDom(theme, accent) {
  currentTheme = theme === "light" ? "light" : "dark";
  currentAccent = ACCENT_OPTIONS.some((a) => a.id === accent) ? accent : "neutral";
  document.documentElement.setAttribute("data-theme", currentTheme);
  document.documentElement.setAttribute("data-accent", currentAccent);
  const moon = document.getElementById("icon-theme-moon");
  const sun = document.getElementById("icon-theme-sun");
  if (moon && sun) {
    moon.classList.toggle("hidden", currentTheme === "light");
    sun.classList.toggle("hidden", currentTheme === "dark");
  }
  refreshVisibleProductImages();
}

function renderToggle(id, checked) {
  return `
    <label class="toggle">
      <input id="${escapeHtml(id)}" type="checkbox" ${checked ? "checked" : ""} />
      <span class="toggle-track"></span>
    </label>
  `;
}

function categorySvg(cat) {
  if (cat === "headset") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/></svg>`;
  }
  if (cat === "mouse") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="3" width="12" height="18" rx="6"/><line x1="12" y1="7" x2="12" y2="11"/></svg>`;
  }
  if (cat === "keyboard") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="6" y1="9" x2="6" y2="9"/><line x1="10" y1="9" x2="10" y2="9"/><line x1="14" y1="9" x2="14" y2="9"/><line x1="18" y1="9" x2="18" y2="9"/><line x1="7" y1="15" x2="17" y2="15"/></svg>`;
  }
  if (cat === "gamepad") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="6" width="20" height="12" rx="4"/><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="15.5" cy="11" r="1"/><circle cx="17.5" cy="13" r="1"/></svg>`;
  }
  return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/></svg>`;
}

function categoryLabel(cat) {
  if (cat === "headset") return t("cat_headset");
  if (cat === "mouse") return t("cat_mouse");
  if (cat === "keyboard") return t("cat_keyboard");
  if (cat === "gamepad") return t("cat_gamepad");
  return t("cat_other");
}

function updateNavActiveStates() {
  const ov = document.getElementById("btn-overview");
  if (ov) ov.classList.toggle("active", activeView === "__overview__");
  const mx = document.getElementById("btn-mixer");
  if (mx) mx.classList.toggle("active", activeView === "__mixer__");
  document.getElementById("btn-profiles").classList.toggle("active", activeView === "__profiles__");
  const disc = document.getElementById("btn-discovery");
  if (disc) disc.classList.toggle("active", activeView === "__discovery__");
  document.getElementById("btn-settings").classList.toggle("active", activeView === "__settings__");
}

async function initThemeFromConfig() {
  try {
    const cfg = await window.pywebview.api.get_settings();
    const appCfg = cfg.app || {};
    const gCfg = cfg.g733 || {};
    currentG733Colorway = gCfg.colorway || "white";
    window.deviceColorways = cfg.device_colorways || {};
    applyLanguageToStaticDom(appCfg.language || "tr");
    applyThemeToDom(appCfg.theme || "dark", appCfg.accent || "neutral");
  } catch (_) {
    applyLanguageToStaticDom("tr");
    applyThemeToDom("dark", "neutral");
  }
}

async function loadDevices(rescan = false) {
  stopRecorders();
  const listEl = document.getElementById("device-list");
  listEl.innerHTML = `<div class="loading-hint">Taranıyor...</div>`;
  try {
    devices = rescan ? await window.pywebview.api.scan_devices() : await window.pywebview.api.current_devices();
  } catch (err) {
    listEl.innerHTML = `<div class="loading-hint">Tarama hatası.</div>`;
    return;
  }

  if (!devices.length) {
    listEl.innerHTML = `<div class="loading-hint">${t("no_devices_title")}</div>`;
    document.getElementById("device-panel").innerHTML = `
      <div class="card" style="max-width: 560px; margin: 24px auto; text-align: center; align-items: center; padding: 28px;">
        <div class="card-title" style="font-size: 16px;">${t("no_devices_title")}</div>
        <p class="muted" style="line-height: 1.6;">${t("no_devices_desc")}</p>
        <div style="display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; margin-top: 6px;">
          <button id="btn-empty-rescan" class="btn-secondary">${t("btn_rescan_devices")}</button>
          <button id="btn-empty-discovery" class="btn-primary">${t("no_devices_btn")}</button>
        </div>
      </div>
    `;
    const btnEmptyRescan = document.getElementById("btn-empty-rescan");
    if (btnEmptyRescan) {
      btnEmptyRescan.onclick = async () => {
        devices = await window.pywebview.api.scan_devices(true);
        showToast(t("toast_rescanned"));
        await loadDevices();
      };
    }
    const btnEmpty = document.getElementById("btn-empty-discovery");
    if (btnEmpty) btnEmpty.onclick = openDiscoveryView;
    return;
  }

  renderSidebar();
  if (activeView === "__settings__") {
    await openSettingsView();
  } else if (activeView === "__profiles__") {
    await openProfilesView();
  } else if (activeView === "__discovery__") {
    await openDiscoveryView();
  } else if (activeView === "__mixer__") {
    await openMixerView();
  } else if (activeView === "__overview__") {
    await openOverviewView();
  } else {
    const target = devices.find((d) => d.id === activeView) ? activeView : devices[0].id;
    await selectDevice(target);
  }
}

function renderSidebar() {
  if (activeView !== recorderView) stopRecorders();
  recorderView = activeView;
  const listEl = document.getElementById("device-list");
  listEl.innerHTML = "";
  for (const dev of devices) {
    const isActive = dev.id === activeView;
    const btn = document.createElement("button");
    btn.className = `device-item ${isActive ? "active" : ""}`;

    let statusSub = escapeHtml(categoryLabel(dev.category));
    const bat = cachedBatteries[dev.id] ||
      (dev.id === "logitech-g733" ? cachedG733Battery : null) ||
      (dev.id === "wraith-w1" ? cachedW1Battery : null);
    if (bat && bat.available && bat.percent != null) {
      statusSub = `<span style="color: var(--success); font-weight: 600;">%${escapeHtml(bat.percent)}${bat.charging ? " ⚡" : ""}</span>`;
    } else if (dev.id === "wraith-w1") {
      statusSub = "8K Wireless";
    }

    const assetSrc = getDeviceAsset(dev.id, dev.category);
    btn.innerHTML = `
      <div class="device-thumb-wrap">
        <img class="device-thumb" src="${escapeHtml(assetSrc)}" alt="${escapeHtml(dev.name)}" onerror="this.style.display='none'; this.nextElementSibling.style.display='grid';" />
        <span style="display: none; place-items: center; color: var(--muted);">${categorySvg(dev.category)}</span>
      </div>
      <div class="device-info-col">
        <div class="device-name">${escapeHtml(dev.name)}</div>
        <div class="device-sub-row">
          <span>${statusSub}</span>
          ${isActive ? `<span class="active-pill">AKTİF</span>` : ""}
        </div>
      </div>
    `;
    btn.onclick = () => selectDevice(dev.id);
    listEl.appendChild(btn);
  }
  updateNavActiveStates();
}

async function refreshAllBatteries() {
  try {
    const allBats = await window.pywebview.api.get_all_batteries();
    if (allBats && typeof allBats === "object") {
      for (const [devId, bat] of Object.entries(allBats)) {
        if (bat && typeof bat === "object") {
          cachedBatteries[devId] = bat;
        }
      }
      if (cachedBatteries["logitech-g733"]) {
        cachedG733Battery = cachedBatteries["logitech-g733"];
        if (activeView === "logitech-g733") {
          updateG733BatteryDom(cachedG733Battery);
        }
      }
      if (cachedBatteries["wraith-w1"]) {
        cachedW1Battery = cachedBatteries["wraith-w1"];
        const w1Badge = document.getElementById("w1-bat-badge");
        if (w1Badge) {
          w1Badge.textContent = cachedW1Battery.available && cachedW1Battery.percent != null
            ? `%${cachedW1Battery.percent}${cachedW1Battery.charging ? " ⚡" : ""}` : "—";
        }
      }
    }
  } catch (_) {}

  renderSidebar();
}

function startBatteryAutoRefresh() {
  clearInterval(batteryPollTimer);
  refreshAllBatteries();
  batteryPollTimer = setInterval(refreshAllBatteries, 20000);
}

function updateG733BatteryDom(bat) {
  const badgeEl = document.getElementById("g733-bat-badge");
  const fillEl = document.getElementById("g733-bat-fill");
  const voltEl = document.getElementById("g733-bat-volt");
  if (!badgeEl || !fillEl || !voltEl) return;

  const pct = bat && bat.available && bat.percent != null ? bat.percent : null;
  badgeEl.textContent = pct != null ? `%${pct}${bat.charging ? " · Şarj" : ""}` : "Kapalı";
  fillEl.style.width = `${Number(pct ?? 0)}%`;
  voltEl.textContent = bat && bat.voltage_mv ? `${bat.voltage_mv} mV` : "Beklemede";
}

let recorderView = null;
let activeRecorderCleanup = null;
function stopRecorders() {
  if (typeof stopMacroRecording === "function") stopMacroRecording();
  activeRecorderCleanup?.();
}

function supports(state, capability) {
  return state.capabilities?.includes(capability) === true;
}

// Keep a confirmed snapshot for rollback even if the device disconnects during a write.
function deviceWriter(panel, state, redraw) {
  return async (request) => {
    const owner = panel.firstElementChild;
    let res;
    try {
      res = await request;
    } catch (error) {
      res = { ok: false, error: String(error) };
    }
    if (panel.firstElementChild !== owner) return null;
    if (!res || res.ok === false) {
      showToast([t("device_failed"), res?.error].filter(Boolean).join(" · "));
      redraw();
      return null;
    }
    const { ok, zone, slot, gains, color, ...values } = res;
    if (zone != null) {
      state.rgb[zone] = { ...values, color };
    } else if (gains) {
      state.eq = { ...state.eq, gains };
    } else if (color) {
      state.lightbar = color;
    } else if (Object.keys(values).some(k => /^(output|mic)_(volume|muted)$/.test(k))) {
      for (const key of ["output_volume", "output_muted", "mic_volume", "mic_muted"]) {
        if (key in values) state.audio[key] = values[key];
      }
    } else if (slot != null && state.dpi_slots) {
      const row = state.dpi_slots.find(s => s.slot === slot);
      if (row) row.dpi = values.dpi;
      if (state.active_dpi_slot === slot) state.dpi = values.dpi;
    } else {
      Object.assign(state, values);
      if (values.active_dpi_slot != null && state.dpi_slots) {
        state.dpi = state.dpi_slots.find(s => s.slot === values.active_dpi_slot)?.dpi;
      }
    }
    return res;
  };
}

function filterAudioControls(panel, state, outputId, micId) {
  const outOk = supports(state, "audio") && Boolean(state.audio?.matched_endpoint);
  const micOk = supports(state, "audio") && Boolean(state.audio?.mic_matched_endpoint);
  const outRow = panel.querySelector("#" + outputId)?.closest?.(".control-row");
  const micRow = panel.querySelector("#" + micId)?.closest?.(".control-row");
  if (!outOk && !micOk) {
    if (outRow) outRow.textContent = t("endpoint_missing");
    if (micRow) micRow.style.display = "none";
    return;
  }
  if (!outOk && outRow) outRow.textContent = t("endpoint_missing");
  if (!micOk && micRow) micRow.textContent = t("endpoint_missing");
}

async function selectDevice(deviceId) {
  stopRecorders();
  activeView = deviceId;
  renderSidebar();

  const dev = devices.find((d) => d.id === deviceId);
  if (!dev) return;

  document.getElementById("active-device-name").textContent = dev.name;
  document.getElementById("active-device-meta").textContent = categoryLabel(dev.category);

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `<div class="empty-state">Cihaz verileri okunuyor...</div>`;

  let state;
  try {
    state = await window.pywebview.api.get_device_state(deviceId);
  } catch (err) {
    panel.innerHTML = `<div class="card"><div class="card-title">Bağlantı Hatası</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }

  // Guard against user clicking another tab while awaiting
  if (activeView !== deviceId) return;

  if (!state || (state.error && !(state.id && state.capabilities))) {
    panel.innerHTML = `<div class="card"><div class="card-title">Cihaz Okunamadı</div><p class="muted">${escapeHtml((state && state.error) || "Bilinmeyen hata")}</p></div>`;
    return;
  }

  if (state.ok === false) showToast(t("device_failed"));
  if (deviceId === "logitech-g733" && !supports(state, "generic")) {
    cachedG733Battery = state.battery || null;
    renderSidebar();
    renderG733Panel(panel, state);
  } else if (deviceId === "wraith-w1") {
    if (state.battery && state.battery.available && state.battery.percent != null) {
      cachedW1Battery = state.battery;
      renderSidebar();
    }
    renderWraithW1Panel(panel, dev, state);
  } else if (deviceId === "gamepower-kb") {
    renderKeyboardPanel(panel, dev, state);
  } else if (state.family && dev.category === "headset") {
    renderFamilyHeadsetPanel(panel, dev, state);
  } else if (state.family && dev.category === "mouse") {
    renderFamilyMousePanel(panel, dev, state);
  } else if (state.family === "gamepad") {
    renderGamepadPanel(panel, dev, state);
  } else {
    renderGenericDevicePanel(panel, dev, state);
  }
}

/* ============================================================
   Live Hardware SVG Stages & Smooth SVG EQ Curve
   ============================================================ */
function safeRgb(value, fallback) {
  return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
}

function buildG733StageSvg(topCfg, botCfg) {
  const topMode = topCfg.mode || "fixed";
  const botMode = botCfg.mode || "fixed";
  const topColor = topMode === "off" ? "transparent" : (topMode === "cycle" ? "#38bdf8" : (safeRgb(topCfg.color, "#00e5ff")));
  const botColor = botMode === "off" ? "transparent" : (botMode === "cycle" ? "#a855f7" : (safeRgb(botCfg.color, "#7c3aed")));
  const topOp = topMode === "off" ? 0 : Math.max(0.2, (topCfg.brightness ?? 100) / 100);
  const botOp = botMode === "off" ? 0 : Math.max(0.2, (botCfg.brightness ?? 100) / 100);
  const topCls = topMode === "breathing" ? "led-breathing" : (topMode === "cycle" ? "led-cycle" : "");
  const botCls = botMode === "breathing" ? "led-breathing" : (botMode === "cycle" ? "led-cycle" : "");

  return `
    <svg width="118" height="92" viewBox="0 0 120 96" fill="none" xmlns="http://www.w3.org/2000/svg">
      <!-- Headband -->
      <path d="M24 52 C24 22, 96 22, 96 52" stroke="currentColor" stroke-opacity="0.32" stroke-width="6" stroke-linecap="round"/>
      <path d="M30 46 C30 28, 90 28, 90 46" stroke="currentColor" stroke-opacity="0.16" stroke-width="2.5" stroke-linecap="round"/>
      <!-- Left & Right Earcups -->
      <rect x="14" y="46" width="18" height="36" rx="8" fill="currentColor" fill-opacity="0.12" stroke="currentColor" stroke-opacity="0.32" stroke-width="1.5"/>
      <rect x="88" y="46" width="18" height="36" rx="8" fill="currentColor" fill-opacity="0.12" stroke="currentColor" stroke-opacity="0.32" stroke-width="1.5"/>
      <!-- Live Top LED Zone (Zone 1) -->
      <rect id="svg-g733-top-l" class="${topCls}" x="19" y="51" width="4" height="12" rx="2" fill="${escapeHtml(topColor)}" fill-opacity="${topOp}" style="filter: drop-shadow(0 0 6px ${escapeHtml(topColor)});"/>
      <rect id="svg-g733-top-r" class="${topCls}" x="97" y="51" width="4" height="12" rx="2" fill="${escapeHtml(topColor)}" fill-opacity="${topOp}" style="filter: drop-shadow(0 0 6px ${escapeHtml(topColor)});"/>
      <!-- Live Bottom LED Zone (Zone 0) -->
      <rect id="svg-g733-bot-l" class="${botCls}" x="19" y="65" width="4" height="12" rx="2" fill="${escapeHtml(botColor)}" fill-opacity="${botOp}" style="filter: drop-shadow(0 0 6px ${escapeHtml(botColor)});"/>
      <rect id="svg-g733-bot-r" class="${botCls}" x="97" y="65" width="4" height="12" rx="2" fill="${escapeHtml(botColor)}" fill-opacity="${botOp}" style="filter: drop-shadow(0 0 6px ${escapeHtml(botColor)});"/>
      <!-- Mic boom -->
      <path d="M22 80 C24 89, 38 91, 48 89" stroke="currentColor" stroke-opacity="0.35" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="50" cy="89" r="2.6" fill="currentColor" fill-opacity="0.45"/>
    </svg>
  `;
}

function buildW1StageSvg() {
  return `
    <svg width="84" height="92" viewBox="0 0 84 96" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="20" y="10" width="44" height="76" rx="22" fill="currentColor" fill-opacity="0.09" stroke="currentColor" stroke-opacity="0.32" stroke-width="1.6"/>
      <line x1="42" y1="10" x2="42" y2="38" stroke="currentColor" stroke-opacity="0.22" stroke-width="1.4"/>
      <path d="M20 38 H64" stroke="currentColor" stroke-opacity="0.16" stroke-width="1.2"/>
      <rect x="39" y="20" width="6" height="13" rx="3" fill="var(--accent)" fill-opacity="0.9"/>
      <circle cx="42" cy="60" r="3" fill="var(--accent)" fill-opacity="0.55"/>
    </svg>
  `;
}

function buildKeyboardStageSvg(winLocked) {
  return `
    <svg width="136" height="72" viewBox="0 0 140 72" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="6" y="12" width="128" height="48" rx="8" fill="currentColor" fill-opacity="0.08" stroke="currentColor" stroke-opacity="0.28" stroke-width="1.5"/>
      <rect x="14" y="20" width="112" height="6" rx="2" fill="currentColor" fill-opacity="0.16"/>
      <rect x="14" y="30" width="112" height="6" rx="2" fill="currentColor" fill-opacity="0.14"/>
      <rect x="14" y="40" width="112" height="6" rx="2" fill="currentColor" fill-opacity="0.14"/>
      <!-- Win key indicator -->
      <rect id="svg-kb-winkey" x="24" y="50" width="10" height="5" rx="1.5" fill="${winLocked ? "var(--danger)" : "var(--accent)"}" fill-opacity="0.85"/>
      <rect x="40" y="50" width="54" height="5" rx="1.5" fill="currentColor" fill-opacity="0.2"/>
    </svg>
  `;
}

function renderEqCurveSvg(gains) {
  const w = 600;
  const h = 86;
  const padX = 22;
  const padY = 14;
  const usableW = w - padX * 2;
  const usableH = h - padY * 2;
  const pts = gains.map((g, i) => {
    const x = padX + (i / (gains.length - 1)) * usableW;
    const norm = (12 - g) / 24;
    const y = padY + norm * usableH;
    return [x, y];
  });

  let d = `M ${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const cp1x = p1[0] + (p2[0] - p0[0]) / 6;
    const cp1y = p1[1] + (p2[1] - p0[1]) / 6;
    const cp2x = p2[0] - (p3[0] - p1[0]) / 6;
    const cp2y = p2[1] - (p3[1] - p1[1]) / 6;
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
  }

  const areaD = `${d} L ${pts[pts.length - 1][0].toFixed(1)} ${h} L ${pts[0][0].toFixed(1)} ${h} Z`;
  const midY = (h / 2).toFixed(1);

  return `
    <svg class="eq-curve-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <defs>
        <linearGradient id="eqLineGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stop-color="#38bdf8"/>
          <stop offset="55%" stop-color="#818cf8"/>
          <stop offset="100%" stop-color="#c084fc"/>
        </linearGradient>
        <linearGradient id="eqFillGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.28"/>
          <stop offset="100%" stop-color="#a855f7" stop-opacity="0.01"/>
        </linearGradient>
        <filter id="eqGlow" x="-20%" y="-40%" width="140%" height="180%">
          <feGaussianBlur stdDeviation="3" result="blur"/>
          <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter>
      </defs>
      <line x1="0" y1="${midY}" x2="${w}" y2="${midY}" stroke="currentColor" stroke-opacity="0.12" stroke-dasharray="4 4" stroke-width="1"/>
      <path d="${areaD}" fill="url(#eqFillGrad)"/>
      <path d="${d}" fill="none" stroke="url(#eqLineGrad)" stroke-width="2.6" stroke-linecap="round" filter="url(#eqGlow)"/>
      ${pts.map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.4" fill="#0b0d12" stroke="#38bdf8" stroke-width="1.8"/>`).join("")}
    </svg>
  `;
}

/* ============================================================
   Command Overview Dashboard (Genel Bakış)
   ============================================================ */
async function openOverviewView() {
  activeView = "__overview__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("overview_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `<div class="empty-state">${t("scanning")}</div>`;

  let ov;
  try {
    ov = await window.pywebview.api.get_overview_state();
  } catch (err) {
    panel.innerHTML = `<div class="card"><div class="card-title">Error</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }
  if (activeView !== "__overview__") return;

  const devsSummary = ov.devices_summary || [];
  const aud = ov.master_audio || {};
  const winLocked = Boolean(ov.win_key_lock);
  const profiles = ov.profiles || [];
  const activePid = ov.active_profile_id || "default";
  const game = (ov.game_status || {}).detected_game;

  for (const d of devsSummary) {
    if (d.id === "logitech-g733" && d.battery && d.battery.available) cachedG733Battery = d.battery;
    if (d.id === "wraith-w1" && d.battery && d.battery.available) cachedW1Battery = d.battery;
  }
  renderSidebar();

  panel.innerHTML = `
    <!-- Active Profile & Quick Actions -->
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("quick_cmds")}</div>
          ${game ? `<div class="muted">${t("detected_game")}: <strong style="color: var(--success);">${escapeHtml(game)}</strong></div>` : ""}
        </div>
        <div class="pill-group">
          ${profiles.slice(0, 4).map((p) => `
            <button class="pill ov-prof-btn ${p.id === activePid ? "active" : ""}" data-id="${escapeHtml(p.id)}">${escapeHtml(localizeProfileName(p))}</button>
          `).join("")}
        </div>
      </div>

      <div class="grid-2">
        <button id="qa-mic-mute" class="quick-action-btn ${aud.mic_muted ? "active" : ""}">
          <span>${t("qa_mic")}</span>
          <span class="quick-action-sub">${aud.mic_muted ? t("qa_mic_muted") : t("qa_mic_open")}</span>
        </button>
        <button id="qa-winlock" class="quick-action-btn ${winLocked ? "active" : ""}">
          <span>${t("qa_winlock")}</span>
          <span class="quick-action-sub">${winLocked ? t("qa_winlock_on") : t("qa_winlock_off")}</span>
        </button>
      </div>
    </div>

    <!-- Dynamic Connected Devices Grid -->
    <div class="overview-section-bar">
      <div class="overview-section-title">${t("ov_devices_heading")}</div>
      <button id="btn-ov-rescan" class="btn-secondary ov-rescan-btn">${t("btn_rescan_devices")}</button>
    </div>

    ${devsSummary.length === 0 ? `
      <div class="card" style="text-align: center; align-items: center; padding: 24px;">
        <div class="card-title">${t("no_devices_title")}</div>
        <p class="muted">${t("no_devices_desc")}</p>
        <button id="ov-open-disc" class="btn-primary">${t("no_devices_btn")}</button>
      </div>
    ` : `
      <div class="overview-grid">
        ${devsSummary.map((d) => {
          const b = d.battery || {};
          const badgeText = b.available && b.percent != null
            ? `%${b.percent}${b.charging ? " ⚡" : ""}`
            : (d.id === "logitech-g733" ? t("standby") : t("connected"));
          const badgeCls = (b.available || d.id !== "logitech-g733") ? "green" : "";
          return `
            <div class="overview-card ov-dyn-card" data-dev-id="${escapeHtml(d.id)}">
              <button type="button" class="ov-remove-btn" data-dev-id="${escapeHtml(d.id)}" title="${t("ov_remove_device")}" aria-label="${t("ov_remove_device")}">×</button>
              <div class="overview-thumb">
                <img data-device-img="${escapeHtml(d.id)}" data-device-cat="${escapeHtml(d.category || "")}" src="${escapeHtml(getDeviceAsset(d.id, d.category))}" alt="${escapeHtml(d.name)}" onerror="this.style.display='none'; this.nextElementSibling.style.display='grid';" />
                <span style="display: none; place-items: center; color: var(--muted); transform: scale(1.8);">${categorySvg(d.category)}</span>
              </div>
              <div class="card-header">
                <div class="card-title">${escapeHtml(d.name)}</div>
                <span class="badge ${badgeCls}">${escapeHtml(badgeText)}</span>
              </div>
              <div class="hero-stats">
                ${(d.stats || []).map((st) => {
                  const lblMap = { "ses": "stat_vol", "mikrofon": "stat_mic", "polling": "stat_polling", "dpi": "stat_dpi", "win kilidi": "stat_winlock", "wi̇n ki̇li̇di̇": "stat_winlock", "durum": "connected" };
                  const valMap = { "açık": "stat_open", "kapalı": "stat_closed", "kilitli": "stat_locked", "sessiz": "mixer_muted", "bağlı": "connected", "beklemede": "standby" };
                  const lk = String(st.label || "").toLocaleLowerCase("tr-TR");
                  const vk = String(st.value || "").toLocaleLowerCase("tr-TR");
                  const locLbl = lk === "durum" ? (window.currentLang === "en" ? "STATUS" : "DURUM") : (lblMap[lk] ? t(lblMap[lk]) : st.label);
                  const locVal = valMap[vk] ? t(valMap[vk]) : st.value;
                  return `
                  <div class="hero-stat">
                    <span class="hero-stat-label">${escapeHtml(locLbl)}</span>
                    <span class="hero-stat-val">${escapeHtml(locVal)}</span>
                  </div>
                `;
                }).join("")}
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `}
  `;

  const ovDisc = document.getElementById("ov-open-disc");
  if (ovDisc) ovDisc.onclick = openDiscoveryView;

  const btnOvRescan = document.getElementById("btn-ov-rescan");
  if (btnOvRescan) {
    btnOvRescan.onclick = async () => {
      btnOvRescan.disabled = true;
      try {
        devices = await window.pywebview.api.scan_devices(true);
        cachedBatteries = {};
        renderSidebar();
        await refreshAllBatteries();
        showToast(t("toast_rescanned"));
        await openOverviewView();
      } catch (_) {
        btnOvRescan.disabled = false;
      }
    };
  }

  panel.querySelectorAll(".ov-remove-btn").forEach((rmBtn) => {
    rmBtn.onclick = async (e) => {
      e.stopPropagation();
      const devId = rmBtn.dataset.devId;
      const res = await window.pywebview.api.remove_or_hide_device(devId);
      if (res && res.ok) {
        devices = res.devices || [];
        delete cachedBatteries[devId];
        renderSidebar();
        showToast(t("toast_device_removed"));
        await openOverviewView();
      }
    };
  });

  panel.querySelectorAll(".ov-dyn-card").forEach((card) => {
    card.onclick = () => selectDevice(card.dataset.devId);
  });

  panel.querySelectorAll(".ov-prof-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.apply_profile(btn.dataset.id);
      if (res.ok) {
        showToast(`${localizeProfileName(res.profile)} ✓`);
        await openOverviewView();
      } else {
        showToast(res.error || t("device_failed"));
      }
    };
  });

  document.getElementById("qa-mic-mute").onclick = async () => {
    const nextMute = !aud.mic_muted;
    await window.pywebview.api.set_master_mic_mute(nextMute);
    showToast(nextMute ? t("mixer_muted") : t("mixer_open"));
    await openOverviewView();
  };

  document.getElementById("qa-winlock").onclick = async () => {
    const next = !winLocked;
    const result = await window.pywebview.api.set_any_win_key_lock(next);
    if (!result.ok) return showToast(t("device_failed"));
    showToast(next ? t("qa_winlock_on") : t("qa_winlock_off"));
    await openOverviewView();
  };
}

/* ============================================================
   Logitech G733 Panel
   ============================================================ */
function renderG733Panel(panel, state) {
  const write = deviceWriter(panel, state, () => renderG733Panel(panel, state));
  const bat = state.battery || {};
  const audio = state.audio || {};
  const eq = state.eq || {};
  const syncZones = Boolean(state.sync_zones);
  const rgb = state.rgb || {
    1: { mode: "fixed", color: "#00e5ff", brightness: 100, speed: 2000 },
    0: { mode: "fixed", color: "#7c3aed", brightness: 100, speed: 2000 },
  };
  const gains = eq.gains && eq.gains.length === 10 ? [...eq.gains] : new Array(10).fill(0);

  const batPct = bat.available && bat.percent != null ? bat.percent : null;
  const estHours = batPct != null ? Math.max(1, Math.round((batPct / 100) * 29)) : null;
  const batBadge = batPct != null ? `%${batPct}${bat.charging ? " · Şarj Oluyor" : ""}` : "Kapalı / Beklemede";
  const topCfg = rgb[1] || rgb["1"] || { mode: "fixed", color: "#00e5ff", brightness: 100, speed: 2000 };
  const botCfg = rgb[0] || rgb["0"] || { mode: "fixed", color: "#7c3aed", brightness: 100, speed: 2000 };
  const topGlow = topCfg.mode === "off" ? "transparent" : `${safeRgb(topCfg.color, "#00e5ff")}44`;
  const botGlow = botCfg.mode === "off" ? "transparent" : `${safeRgb(botCfg.color, "#7c3aed")}44`;

  if (state.colorway) currentG733Colorway = state.colorway;
  panel.innerHTML = `
    <!-- OLED Hero Product Showcase -->
    <div id="g733-oled-hero" class="oled-hero" style="--glow-top: ${escapeHtml(topGlow)}; --glow-bot: ${escapeHtml(botGlow)};">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">LOGITECH G733 LIGHTSPEED</div>
      </div>
      <div class="oled-hero-media">
        <img id="g733-hero-img" data-device-img="logitech-g733" class="oled-hero-img" src="${escapeHtml(getDeviceAsset("logitech-g733"))}" alt="Logitech G733" onerror="this.style.display='none';" />
      </div>
      <div class="colorway-bar" title="Kulaklık Gövde Rengi">
        <span class="colorway-label">Gövde Rengi</span>
        ${G733_COLORWAYS.map((cw) => `
          <button class="colorway-dot ${currentG733Colorway === cw.id ? "active" : ""}" data-cw="${cw.id}" title="${cw.label}" style="background: ${cw.swatch};"></button>
        `).join("")}
      </div>
      <div class="oled-callouts">
        <div class="callout-pill">
          <span id="callout-dot-1" class="callout-dot" style="background: ${escapeHtml(topCfg.mode === "off" ? "#52525b" : (safeRgb(topCfg.color, "#00e5ff")))}; color: ${escapeHtml(safeRgb(topCfg.color, "#00e5ff"))};"></span>
          <span>Üst</span>
        </div>
        <div class="callout-pill">
          <span id="callout-dot-0" class="callout-dot" style="background: ${escapeHtml(botCfg.mode === "off" ? "#52525b" : (safeRgb(botCfg.color, "#7c3aed")))}; color: ${escapeHtml(safeRgb(botCfg.color, "#7c3aed"))};"></span>
          <span>Alt</span>
        </div>
      </div>
    </div>

    <!-- Telemetry Strip -->
    <div class="telemetry-strip">
      <div class="telemetry-pill">🔋 <strong id="g733-bat-badge">${escapeHtml(batBadge)}</strong></div>
      <div class="telemetry-pill">⚡ <strong id="g733-bat-volt">${bat.voltage_mv ? `${escapeHtml(bat.voltage_mv)} mV` : "Beklemede"}</strong></div>
      ${audio.matched_endpoint ? `<div class="telemetry-pill">🔊 Ses: <strong id="g733-hero-vol">${escapeHtml(audio.output_volume ?? 0)}%</strong></div>` : ""}
      ${audio.mic_matched_endpoint ? `<div class="telemetry-pill">🎙️ Mikrofon: <strong>${audio.mic_muted ? "Sessizde" : `%${escapeHtml(audio.mic_volume ?? 0)}`}</strong></div>` : ""}
      ${supports(state, "sidetone") ? `<div class="telemetry-pill">🎧 Sidetone: <strong id="g733-hero-side">${escapeHtml(state.sidetone ?? 0)}%</strong></div>` : ""}
    </div>

    <!-- Bento Control Deck (Matching OLED Carbon Screenshot) -->
    <div class="bento-3">
      ${supports(state, "eq") ? `
      <!-- Left: 10-Band Glowing Pro EQ -->
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">EQUALIZER</div>
            <div class="muted">10-Bant Donanımsal Pro EQ</div>
          </div>
        </div>
        <div class="pill-group" id="eq-presets">
          ${Object.keys(EQ_PRESETS).map((name) => `<button class="pill eq-preset-btn" data-preset="${name}">${name}</button>`).join("")}
        </div>
        <div id="g733-eq-curve" class="eq-curve-wrap">
          ${renderEqCurveSvg(gains)}
        </div>
        <div class="eq-grid">
          ${EQ_FREQS.map((freq, idx) => `
            <div class="eq-band">
              <span class="eq-val" id="eq-val-${idx}">${gains[idx] > 0 ? "+" : ""}${escapeHtml(gains[idx])}</span>
              <div class="eq-slider-wrap">
                <input class="eq-slider" id="eq-band-${idx}" type="range" min="-12" max="12" step="1" value="${escapeHtml(gains[idx])}" data-idx="${idx}" />
              </div>
              <span class="eq-freq">${freq.replace("Hz", "")}</span>
            </div>
          `).join("")}
        </div>
      </div>
      ` : ""}

      ${supports(state, "rgb") ? `
      <!-- Center: LIGHTSYNC RGB -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">LIGHTSYNC RGB</div>
          <button id="btn-sync-zones" class="pill ${syncZones ? "active" : ""}">
            ${syncZones ? "Eşitli" : "Eşitle"}
          </button>
        </div>

        ${[1, 0].map((z) => {
          const zCfg = rgb[z] || rgb[String(z)] || { mode: "fixed", color: "#00e5ff", brightness: 100, speed: 2000 };
          const hexUpper = (safeRgb(zCfg.color, "#00e5ff")).toUpperCase();
          return `
          <div id="rgb-zone-box-${z}" class="sub-box" style="${z === 0 && syncZones ? "opacity: 0.4; pointer-events: none;" : ""}">
            <div class="rgb-row">
              <strong style="font-size: 12.5px;">${z === 1 ? "Üst" : "Alt"}</strong>
              <div style="display: flex; align-items: center; gap: 6px;">
                <span id="hex-pill-${z}" class="hex-pill" style="background: ${escapeHtml(hexUpper)};">${escapeHtml(hexUpper)}</span>
                <input id="rgb-color-${z}" type="color" value="${escapeHtml(safeRgb(zCfg.color, "#00e5ff"))}" />
              </div>
            </div>
            <div class="pill-group" data-zone="${z}">
              ${[
                ["fixed", "Sabit"],
                ["breathing", "Nefes"],
                ["cycle", "Gökkuşağı"],
                ["off", "Kapalı"],
              ].map(([m, label]) => `
                <button class="pill rgb-mode-btn ${zCfg.mode === m ? "active" : ""}" data-zone="${z}" data-mode="${m}">${label}</button>
              `).join("")}
            </div>
            <div class="control-row">
              <div class="control-label"><span>Parlaklık</span><strong id="lbl-bright-${z}" class="tabular">${escapeHtml(zCfg.brightness ?? 100)}%</strong></div>
              <input id="rgb-bright-${z}" type="range" min="5" max="100" value="${escapeHtml(zCfg.brightness ?? 100)}" />
            </div>
            <div class="control-row">
              <div class="control-label"><span>Efekt Hızı</span><strong id="lbl-speed-${z}" class="tabular">${escapeHtml(((zCfg.speed ?? 2000) / 1000).toFixed(1))}s</strong></div>
              <input id="rgb-speed-${z}" type="range" min="1000" max="10000" step="500" value="${escapeHtml(zCfg.speed ?? 2000)}" />
            </div>
          </div>
          `;
        }).join("")}
      </div>
      ` : ""}

      <!-- Right Stack: Audio/Mic + Battery -->
      <div style="display: flex; flex-direction: column; gap: 14px;">
        <div class="card" style="flex: 1;">
          <div class="card-header">
            <div class="card-title">SES & MİKROFON</div>
          </div>

          <div class="control-row">
            <div class="control-label">
              <span>Hoparlör · <strong id="lbl-out-vol" class="tabular">${escapeHtml(audio.output_volume ?? 0)}%</strong></span>
              <button id="btn-out-mute" class="mute-btn ${audio.output_muted ? "muted" : ""}">
                ${audio.output_muted ? "Sessiz" : "Açık"}
              </button>
            </div>
            <input id="rng-out-vol" type="range" min="0" max="100" value="${escapeHtml(audio.output_volume ?? 50)}" />
          </div>

          <div class="control-row">
            <div class="control-label">
              <span>Mikrofon · <strong id="lbl-mic-vol" class="tabular">${escapeHtml(audio.mic_volume ?? 0)}%</strong></span>
              <button id="btn-mic-mute" class="mute-btn ${audio.mic_muted ? "muted" : ""}">
                ${audio.mic_muted ? "Sessiz" : "Açık"}
              </button>
            </div>
            <input id="rng-mic-vol" type="range" min="0" max="100" value="${escapeHtml(audio.mic_volume ?? 80)}" />
          </div>

          ${supports(state, "sidetone") ? `<div class="control-row">
            <div class="control-label">
              <span>Sidetone · <strong id="lbl-sidetone" class="tabular">${escapeHtml(state.sidetone ?? 0)}%</strong></span>
            </div>
            <input id="rng-sidetone" type="range" min="0" max="100" value="${escapeHtml(state.sidetone ?? 0)}" />
          </div>` : ""}
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title">PİL DURUMU</div>
            <span class="badge green">${batPct != null ? `%${escapeHtml(batPct)}` : "—"}</span>
          </div>
          <div class="battery-bar-wrap">
            <div id="g733-bat-fill" class="battery-bar-fill" style="width: ${Number(batPct ?? 0)}%"></div>
          </div>
          <div class="muted">${estHours != null ? `Tahmini ~${estHours} saat kullanım süresi` : "Kulaklık beklemede"}</div>
        </div>
      </div>
    </div>
  `;

  // Wire G733 Colorway Picker
  panel.querySelectorAll(".colorway-dot").forEach((dot) => {
    dot.onclick = async () => {
      const cw = dot.dataset.cw;
      currentG733Colorway = cw;
      panel.querySelectorAll(".colorway-dot").forEach((d) => d.classList.toggle("active", d.dataset.cw === cw));
      refreshVisibleProductImages();
      if (!await write(window.pywebview.api.g733_set_colorway(cw))) return;
      const cwObj = G733_COLORWAYS.find((x) => x.id === cw);
      showToast(`G733 rengi: ${cwObj ? cwObj.label : cw}`);
    };
  });

  // Wire audio
  let outMuted = Boolean(audio.output_muted);
  let micMuted = Boolean(audio.mic_muted);

  const rngOut = document.getElementById("rng-out-vol");
  rngOut.oninput = (e) => {
    document.getElementById("lbl-out-vol").textContent = `${e.target.value}%`;
    const hv = document.getElementById("g733-hero-vol");
    if (hv) hv.textContent = `${e.target.value}%`;
  };
  rngOut.onchange = async (e) => {
    if (!await write(window.pywebview.api.g733_set_volume(Number(e.target.value)))) return;
    showToast(`Ses: %${e.target.value}`);
  };

  const btnOutMute = document.getElementById("btn-out-mute");
  btnOutMute.onclick = async () => {
    outMuted = !outMuted;
    if (!await write(window.pywebview.api.g733_set_mute(outMuted))) return;
    btnOutMute.classList.toggle("muted", outMuted);
    btnOutMute.textContent = outMuted ? "Sessizde" : "Açık";
    showToast(outMuted ? "Hoparlör sessize alındı" : "Hoparlör açıldı");
  };

  const rngMic = document.getElementById("rng-mic-vol");
  rngMic.oninput = (e) => (document.getElementById("lbl-mic-vol").textContent = `${e.target.value}%`);
  rngMic.onchange = async (e) => {
    if (!await write(window.pywebview.api.g733_set_mic_volume(Number(e.target.value)))) return;
    showToast(`Mikrofon: %${e.target.value}`);
  };

  const btnMicMute = document.getElementById("btn-mic-mute");
  btnMicMute.onclick = async () => {
    micMuted = !micMuted;
    if (!await write(window.pywebview.api.g733_set_mic_mute(micMuted))) return;
    btnMicMute.classList.toggle("muted", micMuted);
    btnMicMute.textContent = micMuted ? "Sessizde" : "Açık";
    showToast(micMuted ? "Mikrofon sessize alındı" : "Mikrofon açıldı");
  };

  const rngSidetone = document.getElementById("rng-sidetone");
  if (rngSidetone) rngSidetone.oninput = (e) => {
    document.getElementById("lbl-sidetone").textContent = `${e.target.value}%`;
    const hs = document.getElementById("g733-hero-side");
    if (hs) hs.textContent = `${e.target.value}%`;
  };
  if (rngSidetone) rngSidetone.onchange = async (e) => {
    const res = await write(window.pywebview.api.g733_set_sidetone(Number(e.target.value)));
    if (!res) return;
    showToast(res.ok ? `Sidetone: %${e.target.value}` : (res.error || "Sidetone hatası"));
  };

  function refreshG733StagePreview() {
    const heroEl = document.getElementById("g733-oled-hero");
    const cTop = document.getElementById("rgb-color-1").value;
    const cBot = document.getElementById("rgb-color-0").value;
    const mTop = zoneModes[1];
    const mBot = zoneModes[0];
    if (heroEl) {
      heroEl.style.setProperty("--glow-top", mTop === "off" ? "transparent" : `${cTop}44`);
      heroEl.style.setProperty("--glow-bot", mBot === "off" ? "transparent" : `${cBot}44`);
    }
    const dot1 = document.getElementById("callout-dot-1");
    const dot0 = document.getElementById("callout-dot-0");
    if (dot1) {
      dot1.style.background = mTop === "off" ? "#52525b" : cTop;
      dot1.style.color = cTop;
    }
    if (dot0) {
      dot0.style.background = mBot === "off" ? "#52525b" : cBot;
      dot0.style.color = cBot;
    }
    const hp1 = document.getElementById("hex-pill-1");
    const hp0 = document.getElementById("hex-pill-0");
    if (hp1) { hp1.textContent = cTop.toUpperCase(); hp1.style.background = cTop; }
    if (hp0) { hp0.textContent = cBot.toUpperCase(); hp0.style.background = cBot; }
  }

  // Wire RGB
  let isSynced = syncZones;
  const zoneModes = {
    1: (rgb[1] || rgb["1"] || {}).mode || "fixed",
    0: (rgb[0] || rgb["0"] || {}).mode || "fixed",
  };

  function mirrorTopToBottomUi(color, bright, speed, mode) {
    zoneModes[0] = mode;
    document.getElementById("rgb-color-0").value = color;
    document.getElementById("rgb-bright-0").value = bright;
    document.getElementById("lbl-bright-0").textContent = `${bright}%`;
    document.getElementById("rgb-speed-0").value = speed;
    document.getElementById("lbl-speed-0").textContent = `${(speed / 1000).toFixed(1)}s`;
    panel.querySelectorAll('.rgb-mode-btn[data-zone="0"]').forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === mode);
    });
  }

  async function applyRgb(zone) {
    const color = document.getElementById(`rgb-color-${zone}`).value;
    const bright = Number(document.getElementById(`rgb-bright-${zone}`).value);
    const speed = Number(document.getElementById(`rgb-speed-${zone}`).value);
    const mode = zoneModes[zone];
    const res = await write(window.pywebview.api.g733_set_rgb(zone, mode, color, bright, speed));
    if (!res) return;

    if (isSynced && zone === 1) {
      mirrorTopToBottomUi(color, bright, speed, mode);
      refreshG733StagePreview();
      if (!await write(window.pywebview.api.g733_set_rgb(0, mode, color, bright, speed))) return;
      showToast("Her iki bölge eşitlendi");
      return true;
    }
    refreshG733StagePreview();
    showToast(res.ok ? `${zone === 1 ? "Üst" : "Alt"} bölge güncellendi` : (res.error || "RGB hatası"));
  }

  const btnSync = document.getElementById("btn-sync-zones");
  if (btnSync) btnSync.onclick = async () => {
    isSynced = !isSynced;
    if (isSynced && !await applyRgb(1)) return;
    if (!await write(window.pywebview.api.g733_set_sync_zones(isSynced))) return;
    btnSync.classList.toggle("active", isSynced);
    btnSync.textContent = isSynced ? "Bölgeler Eşitli" : "İki Bölgeyi Eşitle";
    const bottomBox = document.getElementById("rgb-zone-box-0");
    bottomBox.style.opacity = isSynced ? "0.4" : "1";
    bottomBox.style.pointerEvents = isSynced ? "none" : "auto";
    if (!isSynced) showToast("Bölgeler bağımsız");
  };

  for (const z of supports(state, "rgb") ? [1, 0] : []) {
    document.getElementById(`rgb-color-${z}`).onchange = () => applyRgb(z);
    const bSlider = document.getElementById(`rgb-bright-${z}`);
    bSlider.oninput = (e) => (document.getElementById(`lbl-bright-${z}`).textContent = `${e.target.value}%`);
    bSlider.onchange = () => applyRgb(z);
    const sSlider = document.getElementById(`rgb-speed-${z}`);
    sSlider.oninput = (e) => (document.getElementById(`lbl-speed-${z}`).textContent = `${(Number(e.target.value) / 1000).toFixed(1)}s`);
    sSlider.onchange = () => applyRgb(z);
  }

  panel.querySelectorAll(".rgb-mode-btn").forEach((btn) => {
    btn.onclick = async () => {
      const z = Number(btn.dataset.zone);
      zoneModes[z] = btn.dataset.mode;
      panel.querySelectorAll(`.rgb-mode-btn[data-zone="${z}"]`).forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      await applyRgb(z);
    };
  });

  // Wire EQ
  async function pushEq() {
    const res = await write(window.pywebview.api.g733_set_eq(gains));
    if (!res) return;
    showToast(res.ok ? "Ekolayzır uygulandı" : (res.error || "EQ hatası"));
  }

  panel.querySelectorAll(".eq-slider").forEach((slider) => {
    slider.oninput = (e) => {
      const idx = Number(e.target.dataset.idx);
      const val = Number(e.target.value);
      gains[idx] = val;
      document.getElementById(`eq-val-${idx}`).textContent = `${val > 0 ? "+" : ""}${val} dB`;
      const curveEl = document.getElementById("g733-eq-curve");
      if (curveEl) curveEl.innerHTML = renderEqCurveSvg(gains);
    };
    slider.onchange = pushEq;
  });

  panel.querySelectorAll(".eq-preset-btn").forEach((btn) => {
    btn.onclick = async () => {
      const preset = EQ_PRESETS[btn.dataset.preset];
      preset.forEach((v, i) => {
        gains[i] = v;
        document.getElementById(`eq-band-${i}`).value = v;
        document.getElementById(`eq-val-${i}`).textContent = `${v > 0 ? "+" : ""}${v} dB`;
      });
      const curveEl = document.getElementById("g733-eq-curve");
      if (curveEl) curveEl.innerHTML = renderEqCurveSvg(gains);
      await pushEq();
    };
  });
  filterAudioControls(panel, state, "rng-out-vol", "rng-mic-vol");
}

/* ============================================================
   Wraith W1 Freestyle Panel
   ============================================================ */
function renderWraithW1Panel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderWraithW1Panel(panel, dev, state));
  const hw = state.hw || {};
  const bat = state.battery || {};
  const dpiSlots = state.dpi_slots || [
    { slot: 0, dpi: 400 },
    { slot: 1, dpi: 800 },
    { slot: 2, dpi: 1600 },
    { slot: 3, dpi: 3200 },
  ];
  let activeSlot = Number(state.active_dpi_slot ?? 0);
  const maxDpi = Number(hw.max_dpi || 30000);
  const pollingHz = Number(state.polling_hz || 1000);
  const lodMm = Number(state.lod_mm ?? 1);
  const debounce = Number(state.debounce ?? 2);
  const sleepTimer = Number(state.sleep_timer ?? 300);

  const pollingRates = state.polling_rates || [];
  const sleepOptions = [
    [30, "30 sn"],
    [60, "1 dk"],
    [180, "3 dk"],
    [300, "5 dk"],
    [600, "10 dk"],
    [900, "15 dk"],
  ];

  const batBadge = bat.available && bat.percent != null
    ? `%${bat.percent}${bat.charging ? " ⚡" : ""}`
    : "8K Wireless";
  const activeDpiObj = dpiSlots.find((s) => s.slot === activeSlot) || dpiSlots[0];
  const w1Cw = getActiveColorwayObj(dev);

  panel.innerHTML = `
    <!-- OLED Hero Showcase: Wraith W1 -->
    <div id="w1-hero" class="oled-hero" style="--glow-top: ${w1Cw.glow || "rgba(56, 189, 248, 0.22)"}; --glow-bot: rgba(99, 102, 241, 0.16);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">WRAITH W1 FREESTYLE</div>
      </div>
      <div class="oled-hero-media">
        <img id="w1-hero-img" data-device-img="wraith-w1" class="oled-hero-img" src="${escapeHtml(getDeviceAsset("wraith-w1"))}" alt="Wraith W1 Freestyle" style="filter: ${w1Cw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      <div class="oled-callouts">
        <div class="callout-pill">
          <span class="callout-dot" style="background: #38bdf8; color: #38bdf8;"></span>
          <span>Sensör: ${escapeHtml(hw.sensor || "PAW3950 30K")}</span>
        </div>
        <div class="callout-pill">
          <span class="callout-dot" style="background: #22c55e; color: #22c55e;"></span>
          <span id="w1-bat-badge">${escapeHtml(batBadge)}</span>
        </div>
      </div>
      ${renderColorwayPickerHtml(dev, "w1")}
    </div>

    <!-- Telemetry Strip -->
    <div class="telemetry-strip">
      <div class="telemetry-pill">⚡ Polling: <strong id="w1-hero-poll">${pollingHz >= 1000 ? `${pollingHz / 1000}K Hz` : `${escapeHtml(pollingHz)} Hz`}</strong></div>
      <div class="telemetry-pill">🎯 Aktif DPI: <strong id="w1-hero-dpi">${escapeHtml(activeDpiObj ? activeDpiObj.dpi : 1600)}</strong></div>
      <div class="telemetry-pill">📏 LOD: <strong id="w1-hero-lod">${escapeHtml(lodMm)} mm</strong></div>
      <div class="telemetry-pill">⏱️ Debounce: <strong>${escapeHtml(debounce)} ms</strong></div>
      <div class="telemetry-pill">💤 Uyku: <strong>${escapeHtml(sleepTimer)} sn</strong></div>
    </div>

    <div class="grid-2">
      <!-- 4-Stage DPI -->
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">4 Kademeli DPI Kontrolü</div>
            <div class="muted">${escapeHtml(hw.sensor || "PAW3950")} · 50 – ${escapeHtml(maxDpi.toLocaleString("tr-TR"))} DPI</div>
          </div>
          <span class="badge">Kademe ${escapeHtml(activeSlot + 1)}</span>
        </div>

        <div style="display: flex; flex-direction: column; gap: 10px;">
          ${dpiSlots.map((s) => `
            <div class="sub-box" id="w1-slot-box-${escapeHtml(s.slot)}" style="border-color: ${s.slot === activeSlot ? "var(--accent)" : "var(--border)"};">
              <div class="control-label">
                <span><strong>Kademe ${escapeHtml(s.slot + 1)}</strong> · <strong id="lbl-w1-dpi-${escapeHtml(s.slot)}">${escapeHtml(s.dpi)} DPI</strong></span>
                <button class="pill w1-slot-activate ${s.slot === activeSlot ? "active" : ""}" data-slot="${escapeHtml(s.slot)}">
                  ${s.slot === activeSlot ? "Aktif" : "Aktif Yap"}
                </button>
              </div>
              <input class="w1-dpi-slider" id="rng-w1-dpi-${escapeHtml(s.slot)}" data-slot="${escapeHtml(s.slot)}" type="range" min="100" max="12800" step="50" value="${Math.min(12800, s.dpi)}" />
            </div>
          `).join("")}
        </div>
      </div>

      <!-- Polling & Sensor -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">Polling Rate & Sensör</div>
          <span id="w1-poll-badge" class="badge accent">${escapeHtml(pollingHz)} Hz</span>
        </div>

        <div class="control-row">
          <div class="control-label"><span>Polling Rate (Bildirim Hızı)</span></div>
          <div class="pill-group">
            ${pollingRates.map((hz) => `
              <button class="pill w1-poll-btn ${hz === pollingHz ? "active" : ""}" data-hz="${escapeHtml(hz)}">
                ${hz >= 1000 ? `${hz / 1000}K Hz` : `${escapeHtml(hz)} Hz`}
              </button>
            `).join("")}
          </div>
        </div>

        <div class="control-row">
          <div class="control-label"><span>Lift-Off Distance (LOD)</span></div>
          <div class="pill-group">
            ${[0.7, 1, 2].map((mm) => `
              <button class="pill w1-lod-btn ${mm === lodMm ? "active" : ""}" data-lod="${mm}">${mm} mm</button>
            `).join("")}
          </div>
        </div>

        <hr class="divider" />

        ${supports(state, "motion_sync") ? `<div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Motion Sync</div>
            <div class="muted" style="font-size: 11.5px;">Sensör verisini USB polling ile senkronize eder</div>
          </div>
          ${renderToggle("chk-w1-motion", state.motion_sync)}
        </div>` : ""}

        ${supports(state, "ripple") ? `<div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Ripple Control</div>
            <div class="muted" style="font-size: 11.5px;">Yüksek DPI'da titremeyi yumuşatır</div>
          </div>
          ${renderToggle("chk-w1-ripple", state.ripple)}
        </div>` : ""}

        ${supports(state, "angle_snap") ? `<div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Angle Snapping</div>
            <div class="muted" style="font-size: 11.5px;">FPS oyunları için kapalı önerilir</div>
          </div>
          ${renderToggle("chk-w1-angle", state.angle_snap)}
        </div>` : ""}

        <div class="control-row" style="margin-top: 2px;">
          <div class="control-label">
            <span>Debounce Süresi</span><strong id="lbl-w1-debounce">${escapeHtml(debounce)} ms</strong>
          </div>
          <input id="rng-w1-debounce" type="range" min="0" max="20" step="1" value="${escapeHtml(debounce)}" />
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div class="card-title">Uyku Zamanlayıcısı</div>
          <span id="w1-sleep-badge" class="badge">${escapeHtml(sleepTimer)} sn</span>
        </div>
        <div class="pill-group">
          ${sleepOptions.map(([sec, label]) => `
            <button class="pill w1-sleep-btn ${sec === sleepTimer ? "active" : ""}" data-sec="${sec}">${label}</button>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Windows Fare Ayarları</div>
          <button id="btn-open-w1-web" class="btn-ghost" style="padding: 4px 10px; font-size: 11.5px;">w1.software</button>
        </div>
        <div class="control-row">
          <div class="control-label">
            <span>İşaretçi Hızı</span><strong id="lbl-w1-speed">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong>
          </div>
          <input id="rng-w1-speed" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
        </div>
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</div>
            <div class="muted" style="font-size: 11.5px;">FPS oyunları için kapalı olması önerilir</div>
          </div>
          ${renderToggle("chk-w1-epp", state.enhance_precision)}
        </div>
      </div>
    </div>

    <div id="w1-macro-studio"></div>
  `;

  mountMouseMacroStudio("w1-macro-studio");

  wireColorwayPicker(panel, dev, "w1", (cwObj) => {
    const hero = document.getElementById("w1-hero");
    const img = document.getElementById("w1-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(56, 189, 248, 0.22)");
    if (img) img.style.filter = cwObj.filter || "none";
  });

  // Wire W1
  panel.querySelectorAll(".w1-dpi-slider").forEach((slider) => {
    slider.oninput = (e) => {
      const slot = Number(e.target.dataset.slot);
      document.getElementById(`lbl-w1-dpi-${slot}`).textContent = `${e.target.value} DPI`;
    };
    slider.onchange = async (e) => {
      const slot = Number(e.target.dataset.slot);
      const dpi = Number(e.target.value);
      const res = await write(window.pywebview.api.w1_set_dpi(slot, dpi));
      if (!res) return;
      showToast(res.ok ? `Kademe ${slot + 1}: ${dpi} DPI` : (res.error || "DPI hatası"));
    };
  });

  panel.querySelectorAll(".w1-slot-activate").forEach((btn) => {
    btn.onclick = async () => {
      const slot = Number(btn.dataset.slot);
      activeSlot = slot;
      if (!await write(window.pywebview.api.w1_switch_dpi_slot(slot))) return;
      panel.querySelectorAll(".w1-slot-activate").forEach((b) => {
        const s = Number(b.dataset.slot);
        b.classList.toggle("active", s === slot);
        b.textContent = s === slot ? "Aktif" : "Aktif Yap";
        const box = document.getElementById(`w1-slot-box-${s}`);
        if (box) box.style.borderColor = s === slot ? "var(--accent)" : "var(--border)";
      });
      showToast(`Aktif kademe: ${slot + 1}`);
    };
  });

  panel.querySelectorAll(".w1-poll-btn").forEach((btn) => {
    btn.onclick = async () => {
      const hz = Number(btn.dataset.hz);
      const res = await write(window.pywebview.api.w1_set_polling_rate(hz));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".w1-poll-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("w1-poll-badge").textContent = `${hz} Hz`;
        showToast(`Polling Rate: ${hz} Hz`);
      }
    };
  });

  panel.querySelectorAll(".w1-lod-btn").forEach((btn) => {
    btn.onclick = async () => {
      const lod = Number(btn.dataset.lod);
      const res = await write(window.pywebview.api.w1_set_lod(lod));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".w1-lod-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        showToast(`LOD: ${lod} mm`);
      }
    };
  });

  if (supports(state, "motion_sync")) document.getElementById("chk-w1-motion").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_motion_sync(e.target.checked))) return;
    showToast(e.target.checked ? "Motion Sync açıldı" : "Motion Sync kapatıldı");
  };
  if (supports(state, "ripple")) document.getElementById("chk-w1-ripple").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_ripple(e.target.checked))) return;
    showToast(e.target.checked ? "Ripple Control açıldı" : "Ripple Control kapatıldı");
  };
  if (supports(state, "angle_snap")) document.getElementById("chk-w1-angle").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_angle_snap(e.target.checked))) return;
    showToast(e.target.checked ? "Angle Snapping açıldı" : "Angle Snapping kapatıldı");
  };

  const rngDeb = document.getElementById("rng-w1-debounce");
  rngDeb.oninput = (e) => (document.getElementById("lbl-w1-debounce").textContent = `${e.target.value} ms`);
  rngDeb.onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_debounce(Number(e.target.value)))) return;
    showToast(`Debounce: ${e.target.value} ms`);
  };

  panel.querySelectorAll(".w1-sleep-btn").forEach((btn) => {
    btn.onclick = async () => {
      const sec = Number(btn.dataset.sec);
      const res = await write(window.pywebview.api.w1_set_sleep_timer(sec));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".w1-sleep-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("w1-sleep-badge").textContent = `${sec} sn`;
        showToast(`Uyku süresi: ${btn.textContent}`);
      }
    };
  });

  const rngSpeed = document.getElementById("rng-w1-speed");
  rngSpeed.oninput = (e) => (document.getElementById("lbl-w1-speed").textContent = `${e.target.value} / 20`);
  rngSpeed.onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_pointer_speed(Number(e.target.value)))) return;
    showToast(`İşaretçi hızı: ${e.target.value}/20`);
  };

  document.getElementById("chk-w1-epp").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_enhance_precision(e.target.checked))) return;
    showToast(e.target.checked ? "Fare ivmesi açıldı" : "Fare ivmesi kapatıldı");
  };

  document.getElementById("btn-open-w1-web").onclick = () => {
    window.pywebview.api.open_url("https://www.w1.software/");
  };
}

/* ============================================================
   Gamepower Keyboard Panel
   ============================================================ */
function renderKeyboardPanel(panel, dev, state) {
  const kbCw = getActiveColorwayObj(dev);
  panel.innerHTML = `
    <!-- OLED Hero Showcase: Gamepower Keyboard -->
    <div id="kb-hero" class="oled-hero" style="--glow-top: ${kbCw.glow || "rgba(148, 163, 184, 0.2)"}; --glow-bot: rgba(56, 189, 248, 0.14);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">GAMEPOWER MEKANİK KLAVYE</div>
      </div>
      <div class="oled-hero-media">
        <img id="kb-hero-img" data-device-img="gamepower-kb" class="oled-hero-img" src="${escapeHtml(getDeviceAsset("gamepower-kb"))}" alt="Gamepower Klavye" style="filter: ${kbCw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      <div class="oled-callouts">
        <div class="callout-pill">
          <span id="kb-callout-dot" class="callout-dot" style="background: ${state.win_key_lock ? "#ef4444" : "#22c55e"}; color: ${state.win_key_lock ? "#ef4444" : "#22c55e"};"></span>
          <span id="kb-hero-lock">Oyun Modu: ${state.win_key_lock ? "Kilitli" : "Açık"}</span>
        </div>
      </div>
      ${renderColorwayPickerHtml(dev, "kb")}
    </div>

    <div class="telemetry-strip">
      <div class="telemetry-pill">⌨️ Kontrolcü: <strong>Sino Wealth</strong></div>
      <div class="telemetry-pill">🔌 Durum: <strong>USB Bağlı</strong></div>
      <div class="telemetry-pill">🎮 Win Kilidi: <strong>${state.win_key_lock ? "Aktif" : "Kapalı"}</strong></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div class="card-title">Oyun Modu (Windows Tuşu Kilidi)</div>
          <span id="kb-lock-badge" class="badge ${state.win_key_lock ? "green" : ""}">
            ${state.win_key_lock ? "Kilitli" : "Açık"}
          </span>
        </div>
        <p class="muted" style="line-height: 1.5;">
          Oyun sırasında yanlışlıkla Windows tuşuna basıp masaüstüne düşmeni engeller. FPS Modu profili açıldığında otomatik devreye girer.
        </p>
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Sol & Sağ Windows Tuşlarını Kilitle</div>
            <div class="muted" style="font-size: 11.5px;">Perixis kapandığında kilit otomatik kalkar</div>
          </div>
          ${renderToggle("chk-kb-winlock", state.win_key_lock)}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Hızlı Medya Kontrolleri</div>
          <span class="badge">Sistem</span>
        </div>
        <p class="muted" style="line-height: 1.5;">Spotify, YouTube veya tarayıcıdaki medyayı tek tıkla kontrol et.</p>
        <div class="pill-group" style="margin-top: 4px;">
          <button class="btn-secondary kb-media-btn" data-action="prev">Önceki</button>
          <button class="btn-primary kb-media-btn" data-action="play_pause">Oynat / Duraklat</button>
          <button class="btn-secondary kb-media-btn" data-action="next">Sonraki</button>
          <button class="btn-ghost kb-media-btn" data-action="mute">Sessiz</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">Donanım Bilgisi</div>
        <span class="badge green">Bağlı</span>
      </div>
      <p class="muted" style="line-height: 1.6;">
        USB Ürün Adı: <strong>${escapeHtml(state.usb_product || "Gaming KB")}</strong> (${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}) · Sino Wealth kontrolcü.<br/>
        Bu model driver'sız olduğu için dahili aydınlatma klavye üzerindeki <code>Fn</code> kombinasyonlarıyla yönetilir.
      </p>
    </div>
  `;

  wireColorwayPicker(panel, dev, "kb", (cwObj) => {
    const hero = document.getElementById("kb-hero");
    const img = document.getElementById("kb-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(148, 163, 184, 0.2)");
    if (img) img.style.filter = cwObj.filter || "none";
  });

  document.getElementById("chk-kb-winlock").onchange = async (e) => {
    const res = await window.pywebview.api.kb_set_win_key_lock(e.target.checked);
    if (!res.ok) {
      e.target.checked = !e.target.checked;
      return showToast(t("device_failed"));
    }
    const badge = document.getElementById("kb-lock-badge");
    badge.textContent = res.win_key_lock ? "Kilitli" : "Açık";
    badge.className = `badge ${res.win_key_lock ? "green" : ""}`;
    const heroLock = document.getElementById("kb-hero-lock");
    if (heroLock) heroLock.textContent = res.win_key_lock ? "Kilitli" : "Açık";
    const stagePrev = document.getElementById("kb-stage-preview");
    if (stagePrev) stagePrev.innerHTML = buildKeyboardStageSvg(res.win_key_lock);
    showToast(res.win_key_lock ? "Windows tuşu kilitlendi" : "Windows tuşu kilidi açıldı");
  };

  panel.querySelectorAll(".kb-media-btn").forEach((btn) => {
    btn.onclick = async () => {
      await window.pywebview.api.kb_media(btn.dataset.action);
      showToast(`Medya: ${btn.textContent.trim()}`);
    };
  });
}

/* ============================================================
   Profiles & Auto Game Detection View
   ============================================================ */
let _cachedInstalledApps = null;

async function openInstalledAppPickerModal(initialExes, onConfirm) {
  const selected = new Set((initialExes || []).map((x) => x.trim()).filter(Boolean));

  const backdrop = document.createElement("div");
  backdrop.className = "app-modal-backdrop";
  backdrop.innerHTML = `
    <div class="app-modal">
      <div class="app-modal-header">
        <div class="card-title">${t("modal_pick_title")}</div>
        <button id="btn-close-app-modal" class="btn-ghost" style="padding: 4px 9px;">✕</button>
      </div>
      <div class="app-modal-search">
        <input id="inp-app-modal-search" class="field-input" type="text" placeholder="${t("modal_search_placeholder")}" autocomplete="off" />
      </div>
      <div id="app-modal-list" class="app-modal-list">
        <div class="empty-state" style="padding: 28px 0;">${t("modal_scanning")}</div>
      </div>
      <div class="app-modal-footer">
        <span id="lbl-app-modal-count" class="muted" style="font-size: 12px;">${selected.size} ${t("modal_selected_count")}</span>
        <div style="display: flex; gap: 8px;">
          <button id="btn-cancel-app-modal" class="btn-ghost">${t("modal_cancel")}</button>
          <button id="btn-done-app-modal" class="btn-primary">${t("modal_done")}</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const close = () => { stopRecorders(); backdrop.remove(); };
  backdrop.addEventListener("click", (ev) => {
    if (ev.target === backdrop) close();
  });
  backdrop.querySelector("#btn-close-app-modal").onclick = close;
  backdrop.querySelector("#btn-cancel-app-modal").onclick = close;
  backdrop.querySelector("#btn-done-app-modal").onclick = () => {
    onConfirm(Array.from(selected));
    close();
  };

  if (!_cachedInstalledApps) {
    try {
      _cachedInstalledApps = await window.pywebview.api.list_installed_apps(false);
    } catch (_) {
      _cachedInstalledApps = [];
    }
  }
  const apps = _cachedInstalledApps || [];

  const listEl = backdrop.querySelector("#app-modal-list");
  const countEl = backdrop.querySelector("#lbl-app-modal-count");
  const searchEl = backdrop.querySelector("#inp-app-modal-search");

  const renderList = (query) => {
    const q = (query || "").trim().toLowerCase();
    const filtered = q
      ? apps.filter((a) => a.name.toLowerCase().includes(q) || a.exe.toLowerCase().includes(q))
      : apps;
    if (filtered.length === 0) {
      listEl.innerHTML = `<div class="empty-state" style="padding: 24px 0;">${t("modal_empty")}</div>`;
      return;
    }
    listEl.innerHTML = filtered.map((a) => {
      const isSel = selected.has(a.exe);
      const initial = (a.name || a.exe || "?").charAt(0).toUpperCase();
      return `
        <button type="button" class="app-picker-item ${isSel ? "selected" : ""}" data-exe="${escapeHtml(a.exe)}">
          ${/^data:image\/png;base64,[A-Za-z0-9+/]+=*$/.test(a.icon)
            ? `<img class="app-picker-icon" src="${escapeHtml(a.icon)}" alt="" />`
            : `<span class="app-picker-icon-fallback">${escapeHtml(initial)}</span>`}
          <div class="app-picker-info">
            <div class="app-picker-name">${escapeHtml(a.name)}</div>
            <div class="app-picker-exe">${escapeHtml(a.exe)}</div>
          </div>
          <span class="app-picker-check">${isSel ? "✓ Seçili" : ""}</span>
        </button>
      `;
    }).join("");

    listEl.querySelectorAll(".app-picker-item").forEach((item) => {
      item.onclick = () => {
        const exe = item.dataset.exe;
        if (selected.has(exe)) selected.delete(exe);
        else selected.add(exe);
        countEl.textContent = `${selected.size} ${t("modal_selected_count")}`;
        renderList(searchEl.value);
      };
    });
  };

  searchEl.oninput = () => renderList(searchEl.value);
  renderList("");
  searchEl.focus();
}

function renderSelectedAppChips(containerEl, exeList, onRemove) {
  if (!containerEl) return;
  if (!exeList || exeList.length === 0) {
    containerEl.innerHTML = `<span class="muted" style="font-size: 12px;">${t("prof_no_apps")}</span>`;
    return;
  }
  containerEl.innerHTML = exeList.map((exe) => `
    <span class="app-chip">
      <span>${escapeHtml(exe)}</span>
      <button type="button" class="app-chip-x" data-exe="${escapeHtml(exe)}" title="Kaldır">×</button>
    </span>
  `).join("");
  containerEl.querySelectorAll(".app-chip-x").forEach((b) => {
    b.onclick = () => onRemove(b.dataset.exe);
  });
}

async function openProfilesView() {
  activeView = "__profiles__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("profiles_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  const data = await window.pywebview.api.get_profiles_state();
  const profiles = data.profiles || [];
  const activeId = data.active_profile_id || "default";
  const autoGame = Boolean(data.auto_game_profiles);
  const gameStatus = data.game_status || {};
  let newProfileApps = [];

  panel.innerHTML = `
    <div class="card">
      <div class="switch-row">
        <div>
          <div class="card-title">${t("prof_auto_title")}</div>
          <div class="muted" style="margin-top: 2px;">
            ${gameStatus.detected_game
              ? `${t("detected_game")}: <strong style="color: var(--success);">${escapeHtml(gameStatus.detected_game)}</strong>`
              : t("prof_auto_desc")}
          </div>
        </div>
        ${renderToggle("chk-auto-game", autoGame)}
      </div>
    </div>

    <div class="grid-2">
      ${profiles.map((p) => {
        const isActive = p.id === activeId;
        const g = p.g733 || {};
        const w = p.w1 || {};
        const kb = p.keyboard || {};
        const triggers = (p.exe_triggers || []).join(", ");
        return `
        <div class="card profile-card" style="border-color: ${isActive ? "var(--accent)" : "var(--border)"};">
          <div class="card-header">
            <div class="card-title">${escapeHtml(localizeProfileName(p))}</div>
            ${isActive ? `<span class="badge accent">${t("badge_active")}</span>` : `<span class="badge">${p.builtin ? t("badge_builtin") : t("badge_custom")}</span>`}
          </div>
          <div class="muted" style="font-size: 12px; line-height: 1.7;">
            ${t("cat_headset")}: RGB <strong>${escapeHtml(g.rgb_mode || "fixed")}</strong> · Sidetone <strong>%${escapeHtml(g.sidetone ?? 0)}</strong><br/>
            ${t("cat_mouse")}: <strong>${escapeHtml(w.polling_hz ? w.polling_hz + " Hz" : t("prof_keep_current"))}</strong>${w.dpi_slot != null ? ` · <strong>${t("prof_stage")} ${escapeHtml(w.dpi_slot + 1)}</strong>` : ""}<br/>
            ${t("cat_keyboard")}: ${t("prof_win_lock")} <strong>${kb.win_key_lock ? t("stat_open") : t("stat_closed")}</strong>
            ${triggers ? `<br/>${t("prof_auto_label")}: <code>${escapeHtml(triggers)}</code>` : ""}
          </div>
          <div class="profile-card-actions">
            <button class="${isActive ? "btn-secondary" : "btn-primary"} profile-apply-btn" data-id="${escapeHtml(p.id)}" style="flex: 1;">
              ${isActive ? t("prof_reapply") : t("prof_activate")}
            </button>
            <button class="btn-secondary profile-edit-btn" data-id="${escapeHtml(p.id)}">${t("prof_edit")}</button>
            <button class="btn-ghost profile-exp-btn" data-id="${escapeHtml(p.id)}">${t("prof_share")}</button>
            ${!p.builtin ? `<button class="btn-ghost profile-del-btn" data-id="${escapeHtml(p.id)}">${t("prof_delete")}</button>` : ""}
          </div>
        </div>
        `;
      }).join("")}
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_new_title")}</div>
      </div>
      <div class="grid-2">
        <div class="control-row">
          <label class="muted">${t("prof_name_label")}</label>
          <input id="inp-prof-name" class="field-input" type="text" placeholder="${t("prof_name_placeholder")}" />
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_apps_label")}</label>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-pick-new-apps" type="button" class="btn-secondary" style="white-space: nowrap;">${t("prof_pick_apps")}</button>
            <div id="new-prof-app-chips" class="app-chips-row"></div>
          </div>
        </div>
      </div>
      <button id="btn-create-profile" class="btn-primary">${t("prof_save")}</button>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_import_title")}</div>
        <span class="badge">JSON</span>
      </div>
      <textarea id="inp-import-json" class="field-input" rows="3" placeholder="${t("prof_import_placeholder")}"></textarea>
      <button id="btn-import-profile" class="btn-secondary">${t("prof_import_btn")}</button>
    </div>
  `;

  const syncNewChips = () => {
    renderSelectedAppChips(document.getElementById("new-prof-app-chips"), newProfileApps, (exe) => {
      newProfileApps = newProfileApps.filter((x) => x !== exe);
      syncNewChips();
    });
  };
  syncNewChips();

  document.getElementById("btn-pick-new-apps").onclick = () => {
    openInstalledAppPickerModal(newProfileApps, (picked) => {
      newProfileApps = picked;
      syncNewChips();
    });
  };

  document.getElementById("chk-auto-game").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("auto_game_profiles", e.target.checked);
    showToast(e.target.checked ? "Otomatik uygulama algılama açıldı" : "Otomatik uygulama algılama kapatıldı");
  };

  panel.querySelectorAll(".profile-apply-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.apply_profile(btn.dataset.id);
      if (res.ok) {
        showToast(`${res.profile.name} uygulandı`);
        await openProfilesView();
      } else {
        showToast(res.error || "Profil uygulanamadı");
      }
    };
  });

  panel.querySelectorAll(".profile-edit-btn").forEach((btn) => {
    btn.onclick = () => {
      const target = profiles.find((p) => p.id === btn.dataset.id);
      if (target) openProfileEditor(target);
    };
  });

  panel.querySelectorAll(".profile-del-btn").forEach((btn) => {
    btn.onclick = async () => {
      await window.pywebview.api.delete_profile(btn.dataset.id);
      showToast("Profil silindi");
      await openProfilesView();
    };
  });

  panel.querySelectorAll(".profile-exp-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.export_profile_json(btn.dataset.id);
      if (res.ok) {
        try {
          await navigator.clipboard.writeText(res.json);
          showToast("Profil JSON olarak panoya kopyalandı!");
        } catch (_) {
          showToast("Profil dışa aktarıldı");
        }
      }
    };
  });

  document.getElementById("btn-import-profile").onclick = async () => {
    const raw = document.getElementById("inp-import-json").value;
    const res = await window.pywebview.api.import_profile_json(raw);
    if (res.ok) {
      showToast(`'${res.profile.name}' içe aktarıldı!`);
      await openProfilesView();
    } else {
      showToast(res.error || "İçe aktarılamadı");
    }
  };

  document.getElementById("btn-create-profile").onclick = async () => {
    const name = document.getElementById("inp-prof-name").value;
    const exes = newProfileApps.join(", ");
    // Created cleanly with default settings; user can customize inside Edit
    const res = await window.pywebview.api.create_profile(name, "", exes, 1000, false);
    if (res.ok) {
      showToast(`'${res.profile.name}' oluşturuldu`);
      await openProfilesView();
    } else {
      showToast(res.error || "Profil oluşturulamadı");
    }
  };
}

function openProfileEditor(profile) {
  const g = profile.g733 || {};
  const w = profile.w1 || {};
  const kb = profile.keyboard || {};
  const gains = Array.isArray(g.eq) && g.eq.length === 10 ? [...g.eq] : new Array(10).fill(0);
  let rgbMode = g.rgb_mode || "fixed";
  let editorApps = [...(profile.exe_triggers || [])];

  document.getElementById("active-device-name").textContent = `${t("prof_edit_title")} · ${localizeProfileName(profile)}`;
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `
    <div style="display: flex; justify-content: space-between; align-items: center;">
      <button id="btn-back-profiles" class="btn-ghost">${t("prof_back")}</button>
      <button id="btn-save-profile" class="btn-primary">${t("prof_save_changes")}</button>
    </div>

    <!-- General & Mouse/Keyboard -->
    <div class="grid-2">
      <div class="card">
        <div class="card-title">${t("prof_general_card")}</div>
        <div class="control-row">
          <label class="muted">${t("prof_name_label")}</label>
          <input id="ed-name" class="field-input" type="text" value="${escapeHtml(profile.name || "")}" />
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_linked_apps")}</label>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-pick-ed-apps" type="button" class="btn-secondary" style="white-space: nowrap;">${t("prof_pick_apps")}</button>
            <div id="ed-app-chips" class="app-chips-row"></div>
          </div>
          <input id="ed-exes" type="hidden" value="${escapeHtml(editorApps.join(", "))}" />
        </div>
        <hr class="divider" />
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">${t("prof_win_lock")}</div>
            <div class="muted" style="font-size: 11.5px;">${t("prof_win_lock_desc")}</div>
          </div>
          ${renderToggle("ed-winlock", Boolean(kb.win_key_lock))}
        </div>
      </div>

      <div class="card">
        <div class="card-title">${t("prof_mouse_card")}</div>
        <div class="control-row">
          <label class="muted">Polling Rate</label>
          <select id="ed-w1-poll" class="field-input">
            <option value="none" ${w.polling_hz == null ? "selected" : ""}>${t("prof_keep_current_long")}</option>
            ${[125, 250, 500, 1000, 2000, 4000, 8000].map((hz) => `
              <option value="${escapeHtml(hz)}" ${Number(w.polling_hz) === hz ? "selected" : ""}>${hz >= 1000 ? `${hz / 1000}K Hz (${escapeHtml(hz)})` : `${escapeHtml(hz)} Hz`}</option>
            `).join("")}
          </select>
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_active_dpi")}</label>
          <select id="ed-w1-slot" class="field-input">
            <option value="none" ${w.dpi_slot == null ? "selected" : ""}>${t("prof_keep_current_long")}</option>
            ${[0, 1, 2, 3].map((s) => `
              <option value="${s}" ${w.dpi_slot != null && Number(w.dpi_slot) === s ? "selected" : ""}>${t("prof_stage")} ${s + 1}</option>
            `).join("")}
          </select>
        </div>
      </div>
    </div>

    <!-- Headset Lighting & Sidetone -->
    <div class="card">
      <div class="card-title">${t("prof_headset_card")}</div>
      <div class="grid-2">
        <div class="control-row">
          <span class="muted">${t("prof_rgb_mode")}</span>
          <div class="pill-group">
            ${[
              ["fixed", t("prof_rgb_fixed")],
              ["breathing", t("prof_rgb_breathing")],
              ["cycle", t("prof_rgb_cycle")],
              ["off", t("prof_rgb_off")],
            ].map(([m, label]) => `
              <button class="pill ed-rgb-mode ${rgbMode === m ? "active" : ""}" data-mode="${m}">${label}</button>
            `).join("")}
          </div>
        </div>
        <div class="grid-2" style="gap: 10px;">
          <div class="rgb-row sub-box" style="flex-direction: row;">
            <span style="font-size: 12.5px; font-weight: 600;">${t("prof_top_color")}</span>
            <input id="ed-c-top" type="color" value="${escapeHtml(g.color_top || "#00e5ff")}" />
          </div>
          <div class="rgb-row sub-box" style="flex-direction: row;">
            <span style="font-size: 12.5px; font-weight: 600;">${t("prof_bot_color")}</span>
            <input id="ed-c-bot" type="color" value="${escapeHtml(g.color_bottom || "#7c3aed")}" />
          </div>
        </div>
      </div>
      <div class="grid-2" style="margin-top: 4px;">
        <div class="control-row">
          <div class="control-label"><span>${t("prof_brightness")}</span><strong id="lbl-ed-bright">${escapeHtml(g.brightness ?? 100)}%</strong></div>
          <input id="ed-bright" type="range" min="5" max="100" value="${escapeHtml(g.brightness ?? 100)}" />
        </div>
        <div class="control-row">
          <div class="control-label"><span>${t("prof_sidetone")}</span><strong id="lbl-ed-side">${escapeHtml(g.sidetone ?? 0)}%</strong></div>
          <input id="ed-side" type="range" min="0" max="100" value="${escapeHtml(g.sidetone ?? 0)}" />
        </div>
      </div>
    </div>

    <!-- G733 10-Band EQ -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">Logitech G733 · 10-Bant Ekolayzır</div>
        <div class="pill-group">
          ${Object.keys(EQ_PRESETS).map((name) => `<button class="pill ed-eq-preset" data-preset="${name}">${name}</button>`).join("")}
        </div>
      </div>
      <div class="eq-grid">
        ${EQ_FREQS.map((freq, idx) => `
          <div class="eq-band">
            <span class="eq-val" id="ed-eq-val-${idx}">${gains[idx] > 0 ? "+" : ""}${escapeHtml(gains[idx])} dB</span>
            <div class="eq-slider-wrap">
              <input class="eq-slider ed-eq-slider" id="ed-eq-band-${idx}" type="range" min="-12" max="12" step="1" value="${escapeHtml(gains[idx])}" data-idx="${idx}" />
            </div>
            <span class="eq-freq">${freq}</span>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  document.getElementById("btn-back-profiles").onclick = openProfilesView;

  const syncEditorChips = () => {
    const hiddenEl = document.getElementById("ed-exes");
    if (hiddenEl) hiddenEl.value = editorApps.join(", ");
    renderSelectedAppChips(document.getElementById("ed-app-chips"), editorApps, (exe) => {
      editorApps = editorApps.filter((x) => x !== exe);
      syncEditorChips();
    });
  };
  syncEditorChips();

  const btnPickEdApps = document.getElementById("btn-pick-ed-apps");
  if (btnPickEdApps) {
    btnPickEdApps.onclick = () => {
      openInstalledAppPickerModal(editorApps, (picked) => {
        editorApps = picked;
        syncEditorChips();
      });
    };
  }

  panel.querySelectorAll(".ed-rgb-mode").forEach((btn) => {
    btn.onclick = () => {
      rgbMode = btn.dataset.mode;
      panel.querySelectorAll(".ed-rgb-mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === rgbMode));
    };
  });

  document.getElementById("ed-bright").oninput = (e) => (document.getElementById("lbl-ed-bright").textContent = `${e.target.value}%`);
  document.getElementById("ed-side").oninput = (e) => (document.getElementById("lbl-ed-side").textContent = `${e.target.value}%`);

  panel.querySelectorAll(".ed-eq-slider").forEach((s) => {
    s.oninput = (e) => {
      const idx = Number(e.target.dataset.idx);
      const val = Number(e.target.value);
      gains[idx] = val;
      document.getElementById(`ed-eq-val-${idx}`).textContent = `${val > 0 ? "+" : ""}${val} dB`;
    };
  });

  panel.querySelectorAll(".ed-eq-preset").forEach((btn) => {
    btn.onclick = () => {
      const preset = EQ_PRESETS[btn.dataset.preset];
      preset.forEach((v, i) => {
        gains[i] = v;
        document.getElementById(`ed-eq-band-${i}`).value = v;
        document.getElementById(`ed-eq-val-${i}`).textContent = `${v > 0 ? "+" : ""}${v} dB`;
      });
    };
  });

  document.getElementById("btn-save-profile").onclick = async () => {
    const pollVal = document.getElementById("ed-w1-poll").value;
    const slotVal = document.getElementById("ed-w1-slot").value;
    const payload = {
      name: document.getElementById("ed-name").value,
      exe_triggers: document.getElementById("ed-exes").value,
      g733: {
        rgb_mode: rgbMode,
        color_top: document.getElementById("ed-c-top").value,
        color_bottom: document.getElementById("ed-c-bot").value,
        brightness: Number(document.getElementById("ed-bright").value),
        speed: g.speed ?? 2000,
        sidetone: Number(document.getElementById("ed-side").value),
        eq: gains,
      },
      w1: {
        polling_hz: pollVal === "none" ? null : Number(pollVal),
        dpi_slot: slotVal === "none" ? null : Number(slotVal),
      },
      keyboard: {
        win_key_lock: document.getElementById("ed-winlock").checked,
      },
    };
    const res = await window.pywebview.api.update_profile(profile.id, payload);
    if (res.ok) {
      showToast(`'${res.profile.name}' kaydedildi`);
      await openProfilesView();
    } else {
      showToast(res.error || "Kaydedilemedi");
    }
  };
}

/* ============================================================
   Multi-Brand Family Panels (SteelSeries/HyperX/Corsair/Razer & Logitech/Compx Mice)
   ============================================================ */
function renderFamilyHeadsetPanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderFamilyHeadsetPanel(panel, dev, state));
  const bat = state.battery || {};
  const audio = state.audio || {};
  const isWired = Boolean(state.wired || bat.wired);
  const pct = !isWired && bat.available && bat.percent != null ? bat.percent : null;
  const hasLighting = supports(state, "lighting");
  const hasHwEq = supports(state, "eq");
  const hasHw71 = supports(state, "surround_71");
  const singleColor = state.single_color_hex || null;
  const light = Object.assign({ mode: "fixed", color: singleColor || "#ef4444", brightness: 100 }, state.lighting || {});
  light.color = safeRgb(light.color, "#ef4444");
  const gains = Array.isArray(state.eq) && state.eq.length === 10 ? [...state.eq] : new Array(10).fill(0);
  const cw = getActiveColorwayObj(dev);
  const heroGlow = hasLighting
    ? (light.mode === "off" ? "transparent" : `${light.color || "#ef4444"}44`)
    : (dev.id === "asus-fusion-300" ? "rgba(239, 68, 68, 0.24)" : (cw.glow || "rgba(56, 189, 248, 0.24)"));
  const deckClass = hasHwEq && hasLighting ? "bento-3" : "grid-2";

  panel.innerHTML = `
    <div id="fh-hero" class="oled-hero" style="--glow-top: ${escapeHtml(heroGlow)}; --glow-bot: rgba(124, 58, 237, 0.16);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">${escapeHtml(dev.name.toUpperCase())}</div>
      </div>
      <div class="oled-hero-media">
        <img id="fh-hero-img" data-device-img="${escapeHtml(dev.id)}" data-device-cat="headset" class="oled-hero-img" src="${escapeHtml(getDeviceAsset(dev.id, "headset"))}" alt="${escapeHtml(dev.name)}" style="filter: ${cw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      ${renderColorwayPickerHtml(dev, "fh")}
    </div>

    <div class="telemetry-strip">
      <div class="telemetry-pill">${isWired ? "🔌 <strong>Kablolu USB 7.1</strong>" : `🔋 <strong>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : t("connected")}</strong>`}</div>
      ${audio.matched_endpoint ? `<div class="telemetry-pill">🔊 Ses: <strong id="fh-out-pill">${escapeHtml(audio.output_volume ?? 0)}%</strong></div>` : ""}
      ${audio.mic_matched_endpoint ? `<div class="telemetry-pill">🎙️ Mikrofon: <strong id="fh-mic-pill">${audio.mic_muted ? "Sessiz" : `%${escapeHtml(audio.mic_volume ?? 0)}`}</strong></div>` : ""}
      ${hasHw71 ? `<div class="telemetry-pill">🎧 7.1 Surround: <strong id="fh-71-pill">${state.surround_71 ? "Açık" : "Kapalı"}</strong></div>` : ""}
      ${supports(state, "sidetone") ? `<div class="telemetry-pill">🎛️ Sidetone: <strong id="fh-side-pill">${escapeHtml(state.sidetone ?? 0)}%</strong></div>` : ""}
    </div>

    <div class="${deckClass}">
      ${hasHwEq ? `
        <!-- 10-Band Glowing Pro EQ -->
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">EQUALIZER</div>
              <div class="muted">10-Bant Pro EQ</div>
            </div>
          </div>
          <div class="pill-group" id="fh-eq-presets">
            ${Object.keys(EQ_PRESETS).map((name) => `<button class="pill fh-eq-preset" data-preset="${name}">${name}</button>`).join("")}
          </div>
          <div id="fh-eq-curve" class="eq-curve-wrap">
            ${renderEqCurveSvg(gains)}
          </div>
          <div class="eq-grid">
            ${EQ_FREQS.map((freq, idx) => `
              <div class="eq-band">
                <span class="eq-val" id="fh-eq-val-${idx}">${gains[idx] > 0 ? "+" : ""}${escapeHtml(gains[idx])}</span>
                <div class="eq-slider-wrap">
                  <input class="eq-slider fh-eq-slider" id="fh-eq-band-${idx}" type="range" min="-12" max="12" step="1" value="${escapeHtml(gains[idx])}" data-idx="${idx}" />
                </div>
                <span class="eq-freq">${freq.replace("Hz", "")}</span>
              </div>
            `).join("")}
          </div>
        </div>
      ` : ""}

      ${hasLighting ? `
        <!-- Headset LED / RGB Lighting -->
        <div class="card">
          <div class="card-header">
            <div class="card-title">AYDINLATMA</div>
            <span id="fh-rgb-hex" class="hex-pill" style="background: ${escapeHtml(light.mode === "off" ? "#3f3f46" : light.color)};">${escapeHtml(light.mode === "off" ? "KAPALI" : light.color.toUpperCase())}</span>
          </div>
          <div class="sub-box">
            <div class="rgb-row">
              <strong style="font-size: 12.5px;">${singleColor ? "Kırmızı ROG LED" : "LED Rengi"}</strong>
              ${singleColor
                ? `<span class="badge accent">ROG Red</span>`
                : `<input id="fh-rgb-color" type="color" value="${escapeHtml(light.color)}" />`}
            </div>
            <div class="pill-group">
              ${(singleColor
                ? [["fixed", "Sabit"], ["breathing", "Nefes"], ["off", "Kapalı"]]
                : [["fixed", "Sabit"], ["breathing", "Nefes"], ["cycle", "Gökkuşağı"], ["off", "Kapalı"]]
              ).map(([m, label]) => `
                <button class="pill fh-rgb-mode ${light.mode === m ? "active" : ""}" data-mode="${m}">${label}</button>
              `).join("")}
            </div>
            <div class="control-row">
              <div class="control-label"><span>Parlaklık</span><strong id="fh-rgb-bright-lbl" class="tabular">${escapeHtml(light.brightness)}%</strong></div>
              <input id="fh-rgb-bright" type="range" min="10" max="100" value="${escapeHtml(light.brightness)}" />
            </div>
          </div>
        </div>
      ` : ""}

      <!-- Audio, Mic & Optional 7.1 / Sidetone -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">SES & MİKROFON</div>
          <span class="badge accent">${escapeHtml(dev.brand)}</span>
        </div>
        <div class="control-row">
          <div class="control-label">
            <span>Hoparlör · <strong id="fh-out-lbl">${escapeHtml(audio.output_volume ?? 50)}%</strong></span>
            <button id="fh-out-mute" class="mute-btn ${audio.output_muted ? "muted" : ""}">${audio.output_muted ? "Sessiz" : "Açık"}</button>
          </div>
          <input id="fh-out-vol" type="range" min="0" max="100" value="${escapeHtml(audio.output_volume ?? 50)}" />
        </div>
        <div class="control-row">
          <div class="control-label">
            <span>Mikrofon · <strong id="fh-mic-lbl">${escapeHtml(audio.mic_volume ?? 80)}%</strong></span>
            <button id="fh-mic-mute" class="mute-btn ${audio.mic_muted ? "muted" : ""}">${audio.mic_muted ? "Sessiz" : "Açık"}</button>
          </div>
          <input id="fh-mic-vol" type="range" min="0" max="100" value="${escapeHtml(audio.mic_volume ?? 80)}" />
        </div>
        ${supports(state, "sidetone") ? `
          <div class="control-row">
            <div class="control-label"><span>Sidetone · <strong id="fh-side-lbl">${escapeHtml(state.sidetone ?? 0)}%</strong></span></div>
            <input id="fh-side" type="range" min="0" max="100" value="${escapeHtml(state.sidetone ?? 0)}" />
          </div>
        ` : ""}
        ${hasHw71 ? `
          <hr class="divider" />
          <div class="switch-row">
            <div>
              <div style="font-size: 13px; font-weight: 600;">7.1 Sanal Surround</div>
              <div class="muted" style="font-size: 11px;">Çevresel ses ve ayak sesi derinliği</div>
            </div>
            ${renderToggle("fh-71", Boolean(state.surround_71))}
          </div>
        ` : ""}
      </div>

      ${!isWired ? `
        <div class="card">
          <div class="card-header">
            <div class="card-title">${supports(state, "inactive_min") ? "PİL & UYKU" : t("connected")}</div>
            <span class="badge green">${pct != null ? `%${escapeHtml(pct)}` : t("connected")}</span>
          </div>
          <div class="battery-bar-wrap">
            <div class="battery-bar-fill" style="width: ${Number(pct ?? 0)}%"></div>
          </div>
          ${supports(state, "inactive_min") ? `<div class="control-row">
            <div class="control-label"><span>Otomatik Uyku Süresi</span><strong id="fh-sleep-lbl">${escapeHtml(state.inactive_min ?? 15)} dk</strong></div>
            <div class="pill-group">
              ${[0, 5, 15, 30, 60].map((m) => `<button class="pill fh-sleep-btn ${Number(state.inactive_min ?? 15) === m ? "active" : ""}" data-min="${m}">${m === 0 ? "Kapalı" : `${m} dk`}</button>`).join("")}
            </div>
          </div>` : ""}
          ${supports(state, "mic_led") ? `
            <div class="control-row">
              <div class="control-label"><span>Mikrofon LED Parlaklığı</span></div>
              <div class="pill-group">
                ${[[0, "Kapalı"], [1, "Düşük"], [2, "Orta"], [3, "Yüksek"]].map(([v, l]) => `<button class="pill fh-mled-btn ${Number(state.mic_led ?? 2) === v ? "active" : ""}" data-lvl="${v}">${l}</button>`).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      ` : `
        <div class="card">
          <div class="card-header">
            <div class="card-title">DONANIM BİLGİSİ</div>
            <span class="badge green">Kablolu USB 7.1</span>
          </div>
          <p class="muted" style="line-height: 1.6;">
            <strong>${escapeHtml(dev.name)}</strong> (${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}) · ${escapeHtml(dev.brand)}.<br/>
            ${audio.matched_endpoint ? escapeHtml(audio.endpoint_name) : t("endpoint_missing")}
          </p>
          <button id="fh-open-win-sound" class="btn-secondary" style="align-self: flex-start;">${t("mixer_win_sound")}</button>
        </div>
      `}
    </div>
  `;

  wireColorwayPicker(panel, dev, "fh", (cwObj) => {
    const hero = document.getElementById("fh-hero");
    const img = document.getElementById("fh-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(56, 189, 248, 0.24)");
    if (img) img.style.filter = cwObj.filter || "none";
  });

  // Wire 10-band EQ
  async function pushFamilyEq() {
    if (!await write(window.pywebview.api.family_headset_set(dev.id, "eq", gains))) return;
    showToast("Ekolayzır uygulandı");
  }
  panel.querySelectorAll(".fh-eq-slider").forEach((sl) => {
    sl.oninput = (e) => {
      const idx = Number(e.target.dataset.idx);
      const val = Number(e.target.value);
      gains[idx] = val;
      document.getElementById(`fh-eq-val-${idx}`).textContent = `${val > 0 ? "+" : ""}${val}`;
      const c = document.getElementById("fh-eq-curve");
      if (c) c.innerHTML = renderEqCurveSvg(gains);
    };
    sl.onchange = pushFamilyEq;
  });
  panel.querySelectorAll(".fh-eq-preset").forEach((btn) => {
    btn.onclick = async () => {
      const preset = EQ_PRESETS[btn.dataset.preset];
      preset.forEach((v, i) => {
        gains[i] = v;
        document.getElementById(`fh-eq-band-${i}`).value = v;
        document.getElementById(`fh-eq-val-${i}`).textContent = `${v > 0 ? "+" : ""}${v}`;
      });
      const c = document.getElementById("fh-eq-curve");
      if (c) c.innerHTML = renderEqCurveSvg(gains);
      await pushFamilyEq();
    };
  });

  // Wire Lighting
  if (hasLighting) {
    const applyFamilyLight = async () => {
      const hexPill = document.getElementById("fh-rgb-hex");
      const hero = document.getElementById("fh-hero");
      if (hexPill) {
        hexPill.style.background = light.mode === "off" ? "#3f3f46" : light.color;
        hexPill.textContent = light.mode === "off" ? "KAPALI" : light.color.toUpperCase();
      }
      if (hero) {
        hero.style.setProperty("--glow-top", light.mode === "off" ? "transparent" : `${light.color}44`);
      }
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "lighting", light))) return;
      showToast("Aydınlatma güncellendi");
    };
    panel.querySelectorAll(".fh-rgb-mode").forEach((btn) => {
      btn.onclick = async () => {
        light.mode = btn.dataset.mode;
        panel.querySelectorAll(".fh-rgb-mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === light.mode));
        await applyFamilyLight();
      };
    });
    const colInp = document.getElementById("fh-rgb-color");
    if (colInp) {
      colInp.onchange = async (e) => {
        light.color = e.target.value;
        await applyFamilyLight();
      };
    }
    const brSl = document.getElementById("fh-rgb-bright");
    if (brSl) {
      brSl.oninput = (e) => (document.getElementById("fh-rgb-bright-lbl").textContent = `${e.target.value}%`);
      brSl.onchange = async (e) => {
        light.brightness = Number(e.target.value);
        await applyFamilyLight();
      };
    }
  }

  let om = Boolean(audio.output_muted);
  let mm = Boolean(audio.mic_muted);
  document.getElementById("fh-out-vol").oninput = (e) => {
    document.getElementById("fh-out-lbl").textContent = `${e.target.value}%`;
    document.getElementById("fh-out-pill").textContent = `${e.target.value}%`;
  };
  document.getElementById("fh-out-vol").onchange = (e) => write(window.pywebview.api.family_headset_set(dev.id, "out_vol", Number(e.target.value)));
  document.getElementById("fh-out-mute").onclick = async (e) => { om = !om; if (!await write(window.pywebview.api.family_headset_set(dev.id, "out_mute", om))) return; e.target.textContent = om ? "Sessiz" : "Açık"; e.target.classList.toggle("muted", om); };
  document.getElementById("fh-mic-vol").oninput = (e) => {
    document.getElementById("fh-mic-lbl").textContent = `${e.target.value}%`;
    const mp = document.getElementById("fh-mic-pill");
    if (mp && !mm) mp.textContent = `%${e.target.value}`;
  };
  document.getElementById("fh-mic-vol").onchange = (e) => write(window.pywebview.api.family_headset_set(dev.id, "mic_vol", Number(e.target.value)));
  document.getElementById("fh-mic-mute").onclick = async (e) => {
    mm = !mm;
    if (!await write(window.pywebview.api.family_headset_set(dev.id, "mic_mute", mm))) return;
    e.target.textContent = mm ? "Sessiz" : "Açık";
    e.target.classList.toggle("muted", mm);
    const mp = document.getElementById("fh-mic-pill");
    if (mp) mp.textContent = mm ? "Sessiz" : `%${document.getElementById("fh-mic-vol").value}`;
  };
  const sideEl = document.getElementById("fh-side");
  if (sideEl) {
    sideEl.oninput = (e) => {
      document.getElementById("fh-side-lbl").textContent = `${e.target.value}%`;
      const sp = document.getElementById("fh-side-pill");
      if (sp) sp.textContent = `${e.target.value}%`;
    };
    sideEl.onchange = (e) => write(window.pywebview.api.family_headset_set(dev.id, "sidetone", Number(e.target.value)));
  }
  const winSndBtn = document.getElementById("fh-open-win-sound");
  if (winSndBtn) {
    winSndBtn.onclick = () => window.pywebview.api.open_url("ms-settings:sound");
  }
  const chk71 = document.getElementById("fh-71");
  if (chk71) {
    chk71.onchange = async (e) => {
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "surround_71", e.target.checked))) return;
      const p71 = document.getElementById("fh-71-pill");
      if (p71) p71.textContent = e.target.checked ? "Açık" : "Kapalı";
      showToast(e.target.checked ? "7.1 Surround açıldı" : "7.1 Surround kapatıldı");
    };
  }
  panel.querySelectorAll(".fh-sleep-btn").forEach((btn) => {
    btn.onclick = async () => {
      const m = Number(btn.dataset.min);
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "inactive_min", m))) return;
      panel.querySelectorAll(".fh-sleep-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("fh-sleep-lbl").textContent = m === 0 ? "Kapalı" : `${m} dk`;
      showToast(`Uyku süresi: ${m === 0 ? "Kapalı" : `${m} dk`}`);
    };
  });
  panel.querySelectorAll(".fh-mled-btn").forEach((btn) => {
    btn.onclick = async () => {
      const lvl = Number(btn.dataset.lvl);
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "mic_led", lvl))) return;
      panel.querySelectorAll(".fh-mled-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      showToast("Mikrofon LED güncellendi");
    };
  });
  filterAudioControls(panel, state, "fh-out-vol", "fh-mic-vol");
}

function renderFamilyMousePanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderFamilyMousePanel(panel, dev, state));
  const bat = state.battery || {};
  const pct = bat.available && bat.percent != null ? bat.percent : null;
  const has = (key) => supports(state, key);
  const hasSlots = has("dpi_slot");
  const canWrite = has("dpi") || has("polling_rate");
  const pollList = has("polling_rate") ? state.polling_rates || [] : [];
  const dpiSlots = Array.isArray(state.dpi_slots) ? state.dpi_slots : [];
  const maxDpi = Number(state.max_dpi || 26000);
  let activeSlot = state.active_dpi_slot != null ? Number(state.active_dpi_slot) : 0;
  const activeDpiVal = state.dpi ?? dpiSlots.find((s) => s.slot === activeSlot)?.dpi ?? null;
  const cw = getActiveColorwayObj(dev);

  panel.innerHTML = `
    <div id="fm-hero" class="oled-hero" style="--glow-top: ${cw.glow || "rgba(56, 189, 248, 0.24)"}; --glow-bot: rgba(99, 102, 241, 0.16);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">${escapeHtml(dev.name.toUpperCase())}</div>
        <div class="oled-hero-sub">${escapeHtml(dev.brand)}</div>
      </div>
      <div class="oled-hero-media">
        <img id="fm-hero-img" data-device-img="${escapeHtml(dev.id)}" data-device-cat="mouse" class="oled-hero-img" src="${escapeHtml(getDeviceAsset(dev.id, "mouse"))}" alt="${escapeHtml(dev.name)}" style="filter: ${cw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      ${renderColorwayPickerHtml(dev, "fm")}
    </div>

    <div class="telemetry-strip">
      <div class="telemetry-pill">🔋 <strong>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : t("connected")}</strong></div>
      ${canWrite ? `
      ${has("dpi") && activeDpiVal != null ? `<div class="telemetry-pill">🎯 DPI: <strong id="fm-dpi-pill">${escapeHtml(activeDpiVal)}</strong></div>` : ""}
      ${has("polling_rate") && state.polling_hz != null ? `<div class="telemetry-pill">⚡ Polling: <strong id="fm-poll-pill">${escapeHtml(state.polling_hz)} Hz</strong></div>` : ""}
      ${has("lod") && state.hw_synced !== false ? `<div class="telemetry-pill">📏 LOD: <strong id="fm-lod-pill">${escapeHtml(state.lod_mm ?? 1)} mm</strong></div>` : ""}
      ${has("debounce") && state.hw_synced !== false ? `<div class="telemetry-pill">⏱️ Debounce: <strong id="fm-deb-pill">${escapeHtml(state.debounce_ms ?? 2)} ms</strong></div>` : ""}
      ` : `<span class="muted">${t("mouse_read_only")}</span>`}
    </div>

    ${canWrite ? `<div class="grid-2">
      ${has("dpi") ? `<!-- DPI Card (multi-stage for Compx/ATK, single slider for Logitech) -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">${hasSlots ? (dpiSlots.length ? `${dpiSlots.length} Kademeli DPI Kontrolü` : "DPI Kontrolü") : "Donanım DPI Kontrolü"}</div>
          <span class="badge accent">${escapeHtml(dev.brand)}</span>
        </div>
        ${hasSlots ? (dpiSlots.length ? `
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${dpiSlots.map((s) => `
              <div class="sub-box" id="fm-slot-box-${escapeHtml(s.slot)}" style="border-color: ${s.slot === activeSlot ? "var(--accent)" : "var(--border)"};">
                <div class="control-label">
                  <span><strong>Kademe ${escapeHtml(s.slot + 1)}</strong> · <strong id="fm-slot-lbl-${escapeHtml(s.slot)}">${escapeHtml(s.dpi)} DPI</strong></span>
                  <button class="pill fm-slot-act ${s.slot === activeSlot ? "active" : ""}" data-slot="${escapeHtml(s.slot)}">
                    ${s.slot === activeSlot ? "Aktif" : "Aktif Yap"}
                  </button>
                </div>
                <input class="fm-slot-sl" data-slot="${escapeHtml(s.slot)}" type="range" min="100" max="${escapeHtml(maxDpi)}" step="50" value="${Math.min(maxDpi, s.dpi)}" />
              </div>
            `).join("")}
          </div>
        ` : `
          <div class="sub-box" style="display: flex; flex-direction: column; gap: 10px; align-items: flex-start;">
            <span class="muted">${window.currentLang === "en" ? "Mouse is asleep or did not reply — move the mouse and refresh to load live DPI stages." : "Fare uyku modunda veya yanıt vermedi — canlı DPI profillerini okumak için fareyi hareket ettirip yenileyin."}</span>
            <button id="fm-dpi-refresh" class="btn-secondary">↻ ${window.currentLang === "en" ? "Refresh" : "Yenile"}</button>
          </div>
        `) : `
          <div class="control-row">
            <div class="control-label"><span>DPI</span><strong id="fm-dpi-lbl">${escapeHtml(state.dpi ?? 800)} DPI</strong></div>
            <input id="fm-dpi" type="range" min="100" max="${escapeHtml(maxDpi)}" step="50" value="${escapeHtml(Math.min(maxDpi, state.dpi ?? 800))}" />
          </div>
        `}
      </div>` : ""}

      ${has("polling_rate") || hasSlots ? `<!-- Polling & Sensor Card -->
      <div class="card">
        <div class="card-header">
          <div class="card-title">Polling Rate & Sensör</div>
          <span id="fm-poll-badge" class="badge accent">${state.polling_hz != null ? `${escapeHtml(state.polling_hz)} Hz` : "—"}</span>
        </div>
        <div class="control-row">
          <div class="control-label"><span>Polling Rate (Bildirim Hızı)</span></div>
          <div class="pill-group">
            ${pollList.map((hz) => `<button class="pill fm-poll-btn ${Number(state.polling_hz) === hz ? "active" : ""}" data-hz="${escapeHtml(hz)}">${hz >= 1000 ? `${hz / 1000}K Hz` : `${escapeHtml(hz)} Hz`}</button>`).join("")}
          </div>
        </div>
        ${hasSlots ? `
          ${has("lod") ? `<div class="control-row">
            <div class="control-label"><span>Lift-Off Distance (LOD)</span></div>
            <div class="pill-group">
              ${[1, 2].map((mm) => `<button class="pill fm-lod-btn ${Number(state.lod_mm ?? 1) === mm ? "active" : ""}" data-lod="${mm}">${mm} mm</button>`).join("")}
            </div>
          </div>` : ""}
          <hr class="divider" />
          ${has("motion_sync") ? `<div class="switch-row">
            <span style="font-size: 13px; font-weight: 600;">Motion Sync</span>
            ${renderToggle("fm-motion", Boolean(state.motion_sync))}
          </div>` : ""}
          ${has("ripple") ? `<div class="switch-row">
            <span style="font-size: 13px; font-weight: 600;">Ripple Control</span>
            ${renderToggle("fm-ripple", Boolean(state.ripple))}
          </div>` : ""}
          ${has("angle_snap") ? `<div class="switch-row">
            <span style="font-size: 13px; font-weight: 600;">Angle Snapping</span>
            ${renderToggle("fm-angle", Boolean(state.angle_snap))}
          </div>` : ""}
          ${has("debounce") ? `<div class="control-row">
            <div class="control-label"><span>Debounce Süresi</span><strong id="fm-deb-lbl">${escapeHtml(state.debounce_ms ?? 2)} ms</strong></div>
            <input id="fm-deb" type="range" min="0" max="20" step="1" value="${escapeHtml(state.debounce_ms ?? 2)}" />
          </div>` : ""}
        ` : ""}
      </div>` : ""}
    </div>
    ` : ""}

    <div class="grid-2">
      ${has("sleep") ? `
        <div class="card">
          <div class="card-header">
            <div class="card-title">Uyku Zamanlayıcısı</div>
            <span id="fm-sleep-badge" class="badge">${escapeHtml(state.sleep_timer_s ?? 300)} sn</span>
          </div>
          <div class="pill-group">
            ${[[30, "30 sn"], [60, "1 dk"], [180, "3 dk"], [300, "5 dk"], [600, "10 dk"], [900, "15 dk"]].map(([sec, lbl]) => `
              <button class="pill fm-sleep-btn ${Number(state.sleep_timer_s ?? 300) === sec ? "active" : ""}" data-sec="${sec}">${lbl}</button>
            `).join("")}
          </div>
        </div>
      ` : ""}

      <div class="card">
        <div class="card-header">
          <div class="card-title">Windows Fare Ayarları</div>
          <span class="badge">${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}</span>
        </div>
        <div class="control-row">
          <div class="control-label"><span>İşaretçi Hızı</span><strong id="fm-spd-lbl">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong></div>
          <input id="fm-spd" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
        </div>
        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</span>
          ${renderToggle("fm-epp", Boolean(state.enhance_precision))}
        </div>
      </div>
    </div>

    <div id="fm-macro-studio"></div>
  `;

  mountMouseMacroStudio("fm-macro-studio");

  wireColorwayPicker(panel, dev, "fm", (cwObj) => {
    const hero = document.getElementById("fm-hero");
    const img = document.getElementById("fm-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(56, 189, 248, 0.24)");
    if (img) img.style.filter = cwObj.filter || "none";
  });

  async function writeMouse(kind, value) {
    return Boolean(await write(window.pywebview.api.family_mouse_set(dev.id, kind, value)));
  }

  const dpiRefreshBtn = panel.querySelector("#fm-dpi-refresh");
  if (dpiRefreshBtn) {
    dpiRefreshBtn.onclick = () => selectDevice(dev.id);
  }

  if (hasSlots) {
    panel.querySelectorAll(".fm-slot-sl").forEach((sl) => {
      sl.oninput = (e) => {
        const s = Number(e.target.dataset.slot);
        document.getElementById(`fm-slot-lbl-${s}`).textContent = `${e.target.value} DPI`;
        const pill = document.getElementById("fm-dpi-pill");
        if (s === activeSlot && pill) pill.textContent = e.target.value;
      };
      sl.onchange = async (e) => {
        const s = Number(e.target.dataset.slot);
        const dpi = Number(e.target.value);
        if (!await writeMouse("dpi_slot", { slot: s, dpi })) return;
        showToast(`Kademe ${s + 1}: ${dpi} DPI`);
      };
    });
    panel.querySelectorAll(".fm-slot-act").forEach((btn) => {
      btn.onclick = async () => {
        const s = Number(btn.dataset.slot);
        if (!await writeMouse("switch_slot", s)) return;
        activeSlot = s;
        const slEl = panel.querySelector(`.fm-slot-sl[data-slot="${s}"]`);
        const pill = document.getElementById("fm-dpi-pill");
        if (slEl && pill) pill.textContent = slEl.value;
        panel.querySelectorAll(".fm-slot-act").forEach((b) => {
          const bs = Number(b.dataset.slot);
          b.classList.toggle("active", bs === s);
          b.textContent = bs === s ? "Aktif" : "Aktif Yap";
          const box = document.getElementById(`fm-slot-box-${bs}`);
          if (box) box.style.borderColor = bs === s ? "var(--accent)" : "var(--border)";
        });
        showToast(`Aktif kademe: ${s + 1}`);
      };
    });
    panel.querySelectorAll(".fm-lod-btn").forEach((btn) => {
      btn.onclick = async () => {
        const mm = Number(btn.dataset.lod);
        if (!await writeMouse("lod", mm)) return;
        panel.querySelectorAll(".fm-lod-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("fm-lod-pill").textContent = `${mm} mm`;
        showToast(`LOD: ${mm} mm`);
      };
    });
    if (has("motion_sync")) document.getElementById("fm-motion").onchange = (e) => writeMouse("motion_sync", e.target.checked);
    if (has("ripple")) document.getElementById("fm-ripple").onchange = (e) => writeMouse("ripple", e.target.checked);
    if (has("angle_snap")) document.getElementById("fm-angle").onchange = (e) => writeMouse("angle_snap", e.target.checked);
    const deb = document.getElementById("fm-deb");
    if (deb) deb.oninput = (e) => {
      document.getElementById("fm-deb-lbl").textContent = `${e.target.value} ms`;
      document.getElementById("fm-deb-pill").textContent = `${e.target.value} ms`;
    };
    if (deb) deb.onchange = (e) => writeMouse("debounce", Number(e.target.value));
    panel.querySelectorAll(".fm-sleep-btn").forEach((btn) => {
      btn.onclick = async () => {
        const sec = Number(btn.dataset.sec);
        if (!await writeMouse("sleep", sec)) return;
        panel.querySelectorAll(".fm-sleep-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("fm-sleep-badge").textContent = `${sec} sn`;
        showToast(`Uyku süresi: ${btn.textContent}`);
      };
    });
  } else {
    const dpiSl = document.getElementById("fm-dpi");
    if (dpiSl) {
      dpiSl.oninput = (e) => {
        document.getElementById("fm-dpi-lbl").textContent = `${e.target.value} DPI`;
        document.getElementById("fm-dpi-pill").textContent = e.target.value;
      };
      dpiSl.onchange = async (e) => {
        if (!await writeMouse("dpi", Number(e.target.value))) return;
        showToast(`DPI: ${e.target.value}`);
      };
    }
  }
  panel.querySelectorAll(".fm-poll-btn").forEach((btn) => {
    btn.onclick = async () => {
      const hz = Number(btn.dataset.hz);
      if (!await writeMouse("polling", hz)) return;
      panel.querySelectorAll(".fm-poll-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("fm-poll-pill").textContent = `${hz} Hz`;
      document.getElementById("fm-poll-badge").textContent = `${hz} Hz`;
      showToast(`Polling Rate: ${hz} Hz`);
    };
  });
  document.getElementById("fm-spd").oninput = (e) => (document.getElementById("fm-spd-lbl").textContent = `${e.target.value} / 20`);
  document.getElementById("fm-spd").onchange = (e) => write(window.pywebview.api.family_mouse_set(dev.id, "speed", Number(e.target.value)));
  document.getElementById("fm-epp").onchange = (e) => write(window.pywebview.api.family_mouse_set(dev.id, "epp", e.target.checked));
}

function renderGamepadPanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderGamepadPanel(panel, dev, state));
  const bat = state.battery || {};
  const pct = bat.available && bat.percent != null ? bat.percent : null;
  const hasLightbar = supports(state, "lightbar");
  const cw = getActiveColorwayObj(dev);

  panel.innerHTML = `
    <div id="gp-hero" class="oled-hero" style="--glow-top: ${cw.glow || "rgba(34, 197, 94, 0.24)"}; --glow-bot: rgba(56, 189, 248, 0.16);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">${escapeHtml(dev.name.toUpperCase())}</div>
        <div class="oled-hero-sub">${escapeHtml(dev.brand)}</div>
      </div>
      <div class="oled-hero-media">
        <img id="gp-hero-img" data-device-img="${escapeHtml(dev.id)}" data-device-cat="gamepad" class="oled-hero-img" src="${escapeHtml(getDeviceAsset(dev.id, "gamepad"))}" alt="${escapeHtml(dev.name)}" style="filter: ${cw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      ${renderColorwayPickerHtml(dev, "gp")}
    </div>

    <div class="telemetry-strip">
      <div class="telemetry-pill">🎮 <strong>${escapeHtml(dev.name)}</strong></div>
      <div class="telemetry-pill">🔋 <strong>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : (bat.charging ? "Kablolu / Şarj" : "Bağlı")}</strong></div>
      <div class="telemetry-pill">🏷️ <strong>${escapeHtml(dev.brand)}</strong></div>
    </div>

    <div class="grid-2">
      ${supports(state, "vibration") ? `<div class="card">
        <div class="card-header">
          <div class="card-title">TİTREŞİM MOTORLARI & TEST</div>
          <span class="badge accent">XInput / HID</span>
        </div>
        <div class="control-row">
          <div class="control-label"><span>Sol Motor (Ağır)</span><strong id="gp-vl-lbl">60%</strong></div>
          <input id="gp-vl" type="range" min="0" max="100" value="60" />
        </div>
        <div class="control-row">
          <div class="control-label"><span>Sağ Motor (Hafif)</span><strong id="gp-vr-lbl">60%</strong></div>
          <input id="gp-vr" type="range" min="0" max="100" value="60" />
        </div>
        <button id="gp-test-vib" class="btn-primary">Seçili Güçte Titreşimi Test Et</button>
      </div>` : ""}

      ${hasLightbar ? `
        <div class="card">
          <div class="card-header">
            <div class="card-title">LIGHTBAR RGB & TETİKLER</div>
            <span id="gp-hex-pill" class="hex-pill" style="background: ${escapeHtml(state.lightbar || "#38bdf8")};">${escapeHtml((state.lightbar || "#38bdf8").toUpperCase())}</span>
          </div>
          <div class="rgb-row">
            <span style="font-size: 12.5px; font-weight: 600;">Lightbar Rengi</span>
            <input id="gp-lightbar-color" type="color" value="${escapeHtml(state.lightbar || "#38bdf8")}" />
          </div>
          ${supports(state, "triggers") ? `
            <hr class="divider" />
            <div class="control-row">
              <div class="control-label"><span>Adaptive Triggers (L2 / R2)</span></div>
              <div class="pill-group">
                ${[["off", "Kapalı"], ["resistance", "Direnç"], ["weapon", "Silah Tetiği"]].map(([m, l]) => `
                  <button class="pill gp-trig-btn ${(state.trigger_mode || "off") === m ? "active" : ""}" data-mode="${m}">${l}</button>
                `).join("")}
              </div>
            </div>
          ` : ""}
          ${supports(state, "player_leds") ? `<div class="control-row">
              <div class="control-label"><span>Player LED Göstergesi</span></div>
              <div class="pill-group">
                ${[0, 1, 2, 3, 4].map((n) => `<button class="pill gp-pled-btn ${Number(state.player_leds ?? 1) === n ? "active" : ""}" data-n="${n}">${n === 0 ? "Kapalı" : `${n} LED`}</button>`).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      ` : `
        <div class="card">
          <div class="card-header">
            <div class="card-title">DONANIM BİLGİSİ</div>
            <span class="badge green">Bağlı</span>
          </div>
          <p class="muted" style="line-height: 1.6;">
            Kimlik: <code>${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}</code> · Marka: <strong>${escapeHtml(dev.brand)}</strong><br/>
            Windows XInput / HID oyun kumandası olarak algılandı.
          </p>
        </div>
      `}
    </div>
  `;

  wireColorwayPicker(panel, dev, "gp", (cwObj) => {
    const hero = document.getElementById("gp-hero");
    const img = document.getElementById("gp-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(34, 197, 94, 0.24)");
    if (img) img.style.filter = cwObj.filter || "none";
  });

  if (supports(state, "vibration")) {
    document.getElementById("gp-vl").oninput = (e) => (document.getElementById("gp-vl-lbl").textContent = `${e.target.value}%`);
    document.getElementById("gp-vr").oninput = (e) => (document.getElementById("gp-vr-lbl").textContent = `${e.target.value}%`);

    document.getElementById("gp-test-vib").onclick = async () => {
      const l = Number(document.getElementById("gp-vl").value);
      const r = Number(document.getElementById("gp-vr").value);
      const res = await write(window.pywebview.api.gamepad_test_vibration(dev.id, l, r));
      if (!res) return;
      showToast(res.ok ? `Titreşim testi (${l}% / ${r}%)` : (res.error || "Test başarısız"));
    };

  }
  panel.querySelectorAll(".gp-trig-btn").forEach((btn) => {
    btn.onclick = async () => {
      const m = btn.dataset.mode;
      const res = await write(window.pywebview.api.gamepad_set_triggers(dev.id, m));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".gp-trig-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        showToast(`Adaptive Trigger: ${btn.textContent}`);
      }
    };
  });

  panel.querySelectorAll(".gp-pled-btn").forEach((btn) => {
    btn.onclick = async () => {
      const n = Number(btn.dataset.n);
      const res = await write(window.pywebview.api.gamepad_set_player_leds(dev.id, n));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".gp-pled-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        showToast(`Player LED: ${n}`);
      }
    };
  });

  const colorInp = document.getElementById("gp-lightbar-color");
  if (colorInp) {
    colorInp.onchange = async (e) => {
      const hex = e.target.value;
      const pill = document.getElementById("gp-hex-pill");
      if (pill) {
        pill.style.background = hex;
        pill.textContent = hex.toUpperCase();
      }
      const res = await write(window.pywebview.api.gamepad_set_lightbar(dev.id, hex));
      if (!res) return;
      showToast(res.ok ? `Lightbar: ${hex.toUpperCase()}` : (res.error || "Renk değiştirilemedi"));
    };
  }
}

/* ============================================================
   Generic / Manually Added Device Panel & USB Discovery View
   ============================================================ */
function renderGenericDevicePanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderGenericDevicePanel(panel, dev, state));
  const isManual = Boolean(dev.extra && dev.extra.manual);
  const cat = dev.category || "other";

  let controlsHtml = `<div class="muted">Bu USB cihaz genel modda bağlı. Geliştirici raporunu kullanarak tam donanım protokolü eklenebilir.</div>`;
  if (cat === "headset" && supports(state, "audio") && state.audio) {
    const a = state.audio;
    controlsHtml = `
      <div class="control-row">
        <div class="control-label">
          <span>Hoparlör · <strong id="gen-out-lbl">${escapeHtml(a.output_volume ?? 50)}%</strong></span>
          <button id="gen-out-mute" class="mute-btn ${a.output_muted ? "muted" : ""}">${a.output_muted ? "Sessiz" : "Açık"}</button>
        </div>
        <input id="gen-out-vol" type="range" min="0" max="100" value="${escapeHtml(a.output_volume ?? 50)}" />
      </div>
      <div class="control-row">
        <div class="control-label">
          <span>Mikrofon · <strong id="gen-mic-lbl">${escapeHtml(a.mic_volume ?? 80)}%</strong></span>
          <button id="gen-mic-mute" class="mute-btn ${a.mic_muted ? "muted" : ""}">${a.mic_muted ? "Sessiz" : "Açık"}</button>
        </div>
        <input id="gen-mic-vol" type="range" min="0" max="100" value="${escapeHtml(a.mic_volume ?? 80)}" />
      </div>
    `;
  } else if (cat === "mouse" && supports(state, "pointer_speed")) {
    controlsHtml = `
      <div class="control-row">
        <div class="control-label"><span>Windows İşaretçi Hızı</span><strong id="gen-spd-lbl">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong></div>
        <input id="gen-spd" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
      </div>
      <div class="switch-row">
        <span style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</span>
        ${renderToggle("gen-epp", Boolean(state.enhance_precision))}
      </div>
    `;
  } else if (cat === "keyboard" && supports(state, "game_mode")) {
    controlsHtml = `
      <div class="switch-row">
        <span style="font-size: 13px; font-weight: 600;">Oyun Modu (Windows Tuşu Kilidi)</span>
        ${renderToggle("gen-winlock", Boolean(state.win_key_lock))}
      </div>
      <div class="pill-group" style="margin-top: 6px;">
        <button class="btn-secondary gen-media" data-act="prev">Önceki</button>
        <button class="btn-primary gen-media" data-act="play_pause">Oynat / Duraklat</button>
        <button class="btn-secondary gen-media" data-act="next">Sonraki</button>
      </div>
    `;
  }

  const cw = getActiveColorwayObj(dev);
  panel.innerHTML = `
    <div id="gen-hero" class="oled-hero" style="--glow-top: ${cw.glow || "rgba(56, 189, 248, 0.22)"}; --glow-bot: rgba(99, 102, 241, 0.14);">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">${escapeHtml(dev.name.toUpperCase())}</div>
        <div class="oled-hero-sub">${escapeHtml(dev.brand)}</div>
      </div>
      <div class="oled-hero-media">
        <img id="gen-hero-img" data-device-img="${escapeHtml(dev.id)}" data-device-cat="${escapeHtml(cat)}" class="oled-hero-img" src="${escapeHtml(getDeviceAsset(dev.id, cat))}" alt="${escapeHtml(dev.name)}" style="filter: ${cw.filter || "none"};" onerror="this.style.display='none';" />
      </div>
      ${renderColorwayPickerHtml(dev, "gen")}
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${escapeHtml(dev.name)}</div>
          <div class="muted">${escapeHtml(dev.brand)}</div>
        </div>
        <div style="display: flex; align-items: center; gap: 8px;">
          <span class="badge green">${t("connected")}</span>
          <button id="btn-remove-manual" class="btn-ghost">${t("ov_remove_device")}</button>
        </div>
      </div>
      ${controlsHtml}
    </div>
    ${cat === "mouse" && supports(state, "pointer_speed") ? `<div id="gen-macro-studio"></div>` : ""}
  `;

  wireColorwayPicker(panel, dev, "gen", (cwObj) => {
    const hero = document.getElementById("gen-hero");
    const img = document.getElementById("gen-hero-img");
    if (hero) hero.style.setProperty("--glow-top", cwObj.glow || "rgba(56, 189, 248, 0.22)");
    if (img) img.style.filter = cwObj.filter || "none";
  });
  if (cat === "mouse" && supports(state, "pointer_speed")) {
    mountMouseMacroStudio("gen-macro-studio");
  }

  const btnRm = document.getElementById("btn-remove-manual");
  if (btnRm) {
    btnRm.onclick = async () => {
      await window.pywebview.api.remove_or_hide_device(dev.id);
      showToast(t("toast_device_removed"));
      activeView = "__overview__";
      await loadDevices();
    };
  }
  if (cat === "headset" && supports(state, "audio") && state.audio) {
    let om = Boolean(state.audio.output_muted);
    let mm = Boolean(state.audio.mic_muted);
    document.getElementById("gen-out-vol").oninput = (e) => (document.getElementById("gen-out-lbl").textContent = `${e.target.value}%`);
    document.getElementById("gen-out-vol").onchange = (e) => write(window.pywebview.api.generic_set_audio(dev.id, "out_vol", Number(e.target.value)));
    document.getElementById("gen-out-mute").onclick = async (e) => { om = !om; if (!await write(window.pywebview.api.generic_set_audio(dev.id, "out_mute", om))) return; e.target.textContent = om ? "Sessiz" : "Açık"; e.target.classList.toggle("muted", om); };
    document.getElementById("gen-mic-vol").oninput = (e) => (document.getElementById("gen-mic-lbl").textContent = `${e.target.value}%`);
    document.getElementById("gen-mic-vol").onchange = (e) => write(window.pywebview.api.generic_set_audio(dev.id, "mic_vol", Number(e.target.value)));
    document.getElementById("gen-mic-mute").onclick = async (e) => { mm = !mm; if (!await write(window.pywebview.api.generic_set_audio(dev.id, "mic_mute", mm))) return; e.target.textContent = mm ? "Sessiz" : "Açık"; e.target.classList.toggle("muted", mm); };
  } else if (cat === "mouse" && supports(state, "pointer_speed")) {
    document.getElementById("gen-spd").oninput = (e) => (document.getElementById("gen-spd-lbl").textContent = `${e.target.value} / 20`);
    document.getElementById("gen-spd").onchange = (e) => write(window.pywebview.api.generic_set_mouse(dev.id, "speed", Number(e.target.value)));
    document.getElementById("gen-epp").onchange = (e) => write(window.pywebview.api.generic_set_mouse(dev.id, "epp", e.target.checked));
  } else if (cat === "keyboard" && supports(state, "game_mode")) {
    document.getElementById("gen-winlock").onchange = (e) => write(window.pywebview.api.generic_set_keyboard(dev.id, "win_lock", e.target.checked));
    panel.querySelectorAll(".gen-media").forEach((b) => (b.onclick = () => write(window.pywebview.api.generic_set_keyboard(dev.id, "media", b.dataset.act))));
  }
  filterAudioControls(panel, state, "gen-out-vol", "gen-mic-vol");
}

async function openDiscoveryView() {
  activeView = "__discovery__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("discovery_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `<div class="empty-state">USB portları taranıyor...</div>`;

  let unknown = [];
  try {
    unknown = await window.pywebview.api.discover_unknown_devices();
  } catch (err) {
    panel.innerHTML = `<div class="card"><div class="card-title">Tarama Hatası</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }
  if (activeView !== "__discovery__") return;

  panel.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("disc_card_title")}</div>
          <div class="muted">${t("disc_card_desc")}</div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button id="btn-disc-diag" class="btn-ghost">${t("disc_copy_diag")}</button>
          <button id="btn-disc-refresh" class="btn-secondary">${t("disc_rescan")}</button>
        </div>
      </div>
    </div>

    ${unknown.length === 0 ? `
      <div class="card">
        <div class="card-title">${t("disc_all_known_title")}</div>
        <p class="muted">${t("disc_all_known_desc")}</p>
      </div>
    ` : `
      <div class="grid-2">
        ${unknown.map((u, idx) => `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">${escapeHtml(u.product)}</div>
                <div class="muted">${escapeHtml(u.manufacturer)} · <code>${escapeHtml(u.vid)}:${escapeHtml(u.pid)}</code> · ${escapeHtml(u.interface_count)} ${t("disc_channels")}</div>
              </div>
              <span class="badge">${categoryLabel(u.category_guess)}</span>
            </div>
            <div class="muted" style="font-size: 12px;">
              ${t("disc_proto_guess")}: <strong style="color: var(--text);">${escapeHtml(u.protocol_label)}</strong>
            </div>
            <div class="grid-2" style="gap: 8px;">
              <input id="man-name-${idx}" class="field-input" type="text" value="${escapeHtml(u.product)}" />
              <select id="man-cat-${idx}" class="field-input">
                <option value="headset" ${u.category_guess === "headset" ? "selected" : ""}>${t("cat_headset")}</option>
                <option value="mouse" ${u.category_guess === "mouse" ? "selected" : ""}>${t("cat_mouse")}</option>
                <option value="keyboard" ${u.category_guess === "keyboard" ? "selected" : ""}>${t("cat_keyboard")}</option>
                <option value="other" ${u.category_guess === "other" ? "selected" : ""}>${t("cat_other")}</option>
              </select>
            </div>
            <div style="display: flex; gap: 8px;">
              <button class="btn-primary disc-add-btn" data-idx="${idx}" style="flex: 1;">${t("disc_add_btn")}</button>
              <button class="btn-secondary disc-copy-btn" data-idx="${idx}">${t("disc_copy_btn")}</button>
            </div>
          </div>
        `).join("")}
      </div>
    `}
  `;

  const btnDiag = document.getElementById("btn-disc-diag");
  if (btnDiag) {
    btnDiag.onclick = async () => {
      try {
        const rep = await window.pywebview.api.get_diagnostics_report();
        await navigator.clipboard.writeText(JSON.stringify(rep, null, 2));
        showToast(t("toast_diag_copied"));
      } catch (_) {
        showToast("Rapor kopyalanamadı");
      }
    };
  }

  document.getElementById("btn-disc-refresh").onclick = async () => {
    devices = await window.pywebview.api.scan_devices(true);
    cachedBatteries = {};
    renderSidebar();
    await refreshAllBatteries();
    showToast(t("toast_rescanned"));
    await openDiscoveryView();
  };

  panel.querySelectorAll(".disc-add-btn").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.idx);
      const u = unknown[idx];
      const name = document.getElementById(`man-name-${idx}`).value;
      const cat = document.getElementById(`man-cat-${idx}`).value;
      const res = await window.pywebview.api.add_manual_device(u.vid, u.pid, name, u.manufacturer, cat, u.protocol_guess || "generic");
      if (res.ok) {
        showToast(`${res.device.name} eklendi`);
        await loadDevices();
        await openDiscoveryView();
      }
    };
  });

  panel.querySelectorAll(".disc-copy-btn").forEach((btn) => {
    btn.onclick = async () => {
      const u = unknown[Number(btn.dataset.idx)];
      const report = JSON.stringify(u, null, 2);
      try {
        await navigator.clipboard.writeText(report);
        showToast("HID geliştirici raporu panoya kopyalandı");
      } catch (_) {
        showToast(`${u.vid}:${u.pid} (${u.interface_count} kanal)`);
      }
    };
  });
}

/* ============================================================
   Settings & Theme View
   ============================================================ */
async function openSettingsView() {
  activeView = "__settings__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("settings_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  const cfg = await window.pywebview.api.get_settings();
  const hotkeysInfo = await window.pywebview.api.get_hotkeys_info();
  const catInfo = await window.pywebview.api.get_catalog_info();
  const appCfg = cfg.app || {};
  const threshold = Number(appCfg.low_battery_threshold ?? 15);
  const theme = appCfg.theme || currentTheme;
  const accent = appCfg.accent || currentAccent;
  const lang = appCfg.language || window.currentLang || "tr";

  panel.innerHTML = `
    <!-- Language & Version Bar -->
    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">${t("settings_lang_title")}</div>
            <div class="muted">${t("settings_lang_sub")}</div>
          </div>
          <div class="pill-group">
            <button class="pill lang-btn ${lang === "tr" ? "active" : ""}" data-lang="tr">🇹🇷 Türkçe</button>
            <button class="pill lang-btn ${lang === "en" ? "active" : ""}" data-lang="en">🇬🇧 English</button>
          </div>
        </div>
      </div>

      <div id="card-settings-update" class="card">
        <div class="card-header">
          <div>
            <div class="card-title">${t("settings_update_title")}</div>
            <div id="lbl-manual-upd-status" class="muted">${
              latestUpdateInfo && latestUpdateInfo.update_available
                ? `v${escapeHtml(catInfo.app_version || "2.1.2")} → v${escapeHtml(latestUpdateInfo.latest_version)}`
                : `Perixis v${escapeHtml(catInfo.app_version || "2.1.2")}`
            }</div>
          </div>
          <div class="upd-actions">
            <button id="btn-install-upd" class="btn-update-green ${latestUpdateInfo && latestUpdateInfo.update_available ? "" : "hidden"}">
              <span class="update-dot" style="background:#fff;box-shadow:none;width:6px;height:6px;"></span>
              <span id="lbl-install-upd">${t("settings_install_btn")}${latestUpdateInfo && latestUpdateInfo.latest_version ? ` (v${escapeHtml(latestUpdateInfo.latest_version)})` : ""}</span>
            </button>
            <button id="btn-manual-check-upd" class="btn-secondary">${t("settings_update_btn")}</button>
          </div>
        </div>
        <div id="upd-progress-wrap" class="upd-progress-wrap hidden">
          <div class="upd-progress-meta">
            <span id="upd-progress-stage" class="upd-progress-stage">Hazırlanıyor...</span>
            <span id="upd-progress-stats" class="upd-progress-stats">0%</span>
          </div>
          <div class="upd-progress-track">
            <div id="upd-progress-fill" class="upd-progress-fill"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- Appearance & Theme Card -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("settings_appearance")}</div>
        <div class="pill-group">
          <button class="pill theme-mode-btn ${theme === "dark" ? "active" : ""}" data-theme="dark">${t("dark_theme")}</button>
          <button class="pill theme-mode-btn ${theme === "light" ? "active" : ""}" data-theme="light">${t("light_theme")}</button>
        </div>
      </div>

      <div class="control-row">
        <div class="control-label"><span>${t("settings_accent")}</span></div>
        <div class="swatch-grid">
          ${ACCENT_OPTIONS.map((opt) => `
            <button class="swatch-btn ${accent === opt.id ? "active" : ""}" data-accent="${opt.id}">
              <span class="swatch-dot" style="background: ${opt.dot};"></span>
              <span>${t("accent_" + opt.id)}</span>
            </button>
          `).join("")}
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div class="card-title">${t("settings_auto_title")}</div>
          <span class="badge">${t("settings_auto_badge")}</span>
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_reapply")}</span>
          ${renderToggle("chk-auto-reapply", appCfg.auto_reapply)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_startup")}</span>
          ${renderToggle("chk-autostart", appCfg.start_with_windows)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_tray_bats")}</span>
          ${renderToggle("chk-tray-bats", appCfg.tray_battery_icons !== false)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_osd")}</span>
          ${renderToggle("chk-osd", Boolean(appCfg.osd_notifications))}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">${t("settings_hotkeys_title")}</div>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-reset-hotkeys" class="btn-ghost" style="padding: 4px 8px; font-size: 11px;">${t("settings_reset")}</button>
            ${renderToggle("chk-hotkeys", appCfg.hotkeys_enabled !== false)}
          </div>
        </div>
        <div style="display: flex; flex-direction: column; gap: 6px;">
          ${(hotkeysInfo || []).map((hk) => `
            <div class="rgb-row" style="padding: 6px 10px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--border); opacity: ${hk.enabled === false ? "0.55" : "1"};">
              <span style="font-size: 12px; font-weight: 600;">${t("hk_" + hk.action) !== "hk_" + hk.action ? t("hk_" + hk.action) : escapeHtml(hk.label)}</span>
              <div style="display: flex; align-items: center; gap: 8px;">
                ${hk.error ? `<span class="muted">${t("hotkey_failed")} · ${escapeHtml(hk.error)}</span>` : ""}
                <button class="pill hk-bind-btn" data-action="${escapeHtml(hk.action)}" style="font-family: var(--font-mono); font-size: 11px;">${escapeHtml(hk.combo)}</button>
                <label class="toggle">
                  <input class="hk-item-toggle" data-action="${escapeHtml(hk.action)}" type="checkbox" ${hk.enabled !== false ? "checked" : ""} />
                  <span class="toggle-track"></span>
                </label>
              </div>
            </div>
          `).join("")}
        </div>

        <hr class="divider" />
        <div class="card-header">
          <div class="card-title">${t("settings_low_bat")}</div>
          <span class="badge green">${t("badge_active")}</span>
        </div>
        <div class="pill-group">
          ${[10, 15, 20, 25].map((val) => `
            <button class="pill low-bat-btn ${threshold === val ? "active" : ""}" data-val="${val}">%${val}</button>
          `).join("")}
        </div>
      </div>
    </div>
  `;

  // Wire Theme & Accent
  panel.querySelectorAll(".theme-mode-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextTheme = btn.dataset.theme;
      applyThemeToDom(nextTheme, currentAccent);
      await window.pywebview.api.set_app_setting("theme", nextTheme);
      panel.querySelectorAll(".theme-mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.theme === nextTheme));
      showToast(nextTheme === "dark" ? "Koyu tema aktif" : "Açık tema aktif");
    };
  });

  panel.querySelectorAll(".swatch-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextAccent = btn.dataset.accent;
      applyThemeToDom(currentTheme, nextAccent);
      await window.pywebview.api.set_app_setting("accent", nextAccent);
      panel.querySelectorAll(".swatch-btn").forEach((b) => b.classList.toggle("active", b.dataset.accent === nextAccent));
      showToast("Tema rengi güncellendi");
    };
  });

  document.getElementById("chk-auto-reapply").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("auto_reapply", e.target.checked);
    showToast(e.target.checked ? "Otomatik uygulama açıldı" : "Otomatik uygulama kapatıldı");
  };

  document.getElementById("chk-autostart").onchange = async (e) => {
    const res = await window.pywebview.api.set_app_setting("start_with_windows", e.target.checked);
    showToast(res.start_with_windows ? "Windows başlangıcına eklendi" : "Windows başlangıcından kaldırıldı");
  };

  document.getElementById("chk-tray-bats").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("tray_battery_icons", e.target.checked);
    showToast(e.target.checked ? "Görev çubuğu pil ikonları açıldı" : "Görev çubuğu pil ikonları kapatıldı");
  };

  document.getElementById("chk-osd").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("osd_notifications", e.target.checked);
    showToast(e.target.checked ? "Profil/kısayol bildirimleri açıldı" : "Sessiz mod: bildirimler kapatıldı");
  };

  panel.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextLang = btn.dataset.lang;
      applyLanguageToStaticDom(nextLang);
      await window.pywebview.api.set_app_setting("language", nextLang);
      renderSidebar();
      await openSettingsView();
      showToast(nextLang === "en" ? "Language: English" : "Dil: Türkçe");
    };
  });

  const btnManualUpd = document.getElementById("btn-manual-check-upd");
  const btnInstallUpd = document.getElementById("btn-install-upd");
  if (btnInstallUpd) {
    btnInstallUpd.onclick = () => startHybridUpdateFlow();
  }
  if (btnManualUpd) {
    btnManualUpd.onclick = async () => {
      const stEl = document.getElementById("lbl-manual-upd-status");
      btnManualUpd.disabled = true;
      if (stEl) stEl.textContent = t("settings_checking");
      const res = await window.pywebview.api.check_app_update(null);
      btnManualUpd.disabled = false;
      if (res && res.ok && res.update_available) {
        latestUpdateInfo = res;
        showSidebarUpdateButton(res);
        if (stEl) stEl.textContent = `v${res.current_version} → v${res.latest_version}`;
        if (btnInstallUpd) {
          btnInstallUpd.classList.remove("hidden");
          const lbl = document.getElementById("lbl-install-upd");
          if (lbl) lbl.textContent = `${t("settings_install_btn")} (v${res.latest_version})`;
        }
        showToast(`v${res.latest_version} mevcut!`);
      } else if (res && res.ok) {
        latestUpdateInfo = res;
        if (btnInstallUpd) btnInstallUpd.classList.add("hidden");
        if (stEl) stEl.textContent = `${t("settings_up_to_date")} (v${res.current_version})`;
        showToast(t("settings_up_to_date"));
      } else {
        if (stEl) stEl.textContent = (res && res.error) || "Kontrol edilemedi";
      }
    };
  }
  // If an update download is already in progress, re-attach the live progress bar
  syncUpdateProgressUi();

  function hotkeyFailed(result) {
    if (result?.ok) return false;
    showToast([t("hotkey_failed"), result?.error].filter(Boolean).join(" · "));
    return true;
  }
  document.getElementById("chk-hotkeys").onchange = async (e) => {
    if (hotkeyFailed(await window.pywebview.api.set_app_setting("hotkeys_enabled", e.target.checked))) {
      await openSettingsView();
      return;
    }
    showToast(e.target.checked ? "Global kısayollar açıldı" : "Global kısayollar kapatıldı");
    await openSettingsView();
  };

  panel.querySelectorAll(".hk-item-toggle").forEach((chk) => {
    chk.onchange = async (e) => {
      const action = chk.dataset.action;
      if (hotkeyFailed(await window.pywebview.api.set_hotkey_enabled(action, e.target.checked))) {
        e.target.checked = !e.target.checked;
        return;
      }
      const row = chk.closest(".rgb-row");
      if (row) row.style.opacity = e.target.checked ? "1" : "0.55";
      showToast(e.target.checked ? "Kısayol aktif" : "Kısayol kapatıldı");
    };
  });

  document.getElementById("btn-reset-hotkeys").onclick = async () => {
    if (hotkeyFailed(await window.pywebview.api.reset_hotkey_bindings())) return;
    showToast("Kısayollar varsayılana sıfırlandı");
    await openSettingsView();
  };

  activeRecorderCleanup = null;
  panel.querySelectorAll(".hk-bind-btn").forEach((btn) => {
    btn.onclick = () => {
      if (activeRecorderCleanup) activeRecorderCleanup();
      const origText = btn.textContent;
      const action = btn.dataset.action;
      btn.classList.add("active");
      btn.textContent = "Tuşlara bas...";

      const onKeyDown = async (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (ev.key === "Escape") {
          cleanup();
          btn.textContent = origText;
          return;
        }
        // Ignore pure modifier presses
        if (["Control", "Alt", "Shift", "Meta"].includes(ev.key)) return;

        const parts = [];
        if (ev.ctrlKey) parts.push("Ctrl");
        if (ev.altKey) parts.push("Alt");
        if (ev.shiftKey) parts.push("Shift");

        let keyName = ev.key.toUpperCase();
        if (ev.code && ev.code.startsWith("Digit")) keyName = ev.code.replace("Digit", "");
        else if (ev.code && ev.code.startsWith("Key")) keyName = ev.code.replace("Key", "");
        else if (ev.code && ev.code.startsWith("Numpad")) keyName = "NUM" + ev.code.replace("Numpad", "");
        else if (ev.key === " ") keyName = "SPACE";
        else if (ev.key.startsWith("Arrow")) keyName = ev.key.replace("Arrow", "").toUpperCase();

        parts.push(keyName);
        const combo = parts.join("+");
        cleanup();

        const res = await window.pywebview.api.set_hotkey_binding(action, combo);
        if (res.ok) {
          btn.textContent = combo;
          btn.closest(".rgb-row")?.querySelector(".muted")?.remove();
          showToast(`Kısayol güncellendi: ${combo}`);
        } else {
          btn.textContent = origText;
          hotkeyFailed(res);
        }
      };

      const cleanup = () => {
        window.removeEventListener("keydown", onKeyDown, true);
        btn.classList.remove("active");
        activeRecorderCleanup = null;
      };
      activeRecorderCleanup = cleanup;
      window.addEventListener("keydown", onKeyDown, true);
    };
  });

  const btnReapply = document.getElementById("btn-reapply-now");
  if (btnReapply) {
    btnReapply.onclick = async () => {
      const res = await window.pywebview.api.g733_reapply_saved();
      showToast(res.ok ? "Kayıtlı G733 ayarları uygulandı" : (res.error || "Uygulanamadı"));
    };
  }

  panel.querySelectorAll(".low-bat-btn").forEach((btn) => {
    btn.onclick = async () => {
      const val = Number(btn.dataset.val);
      await window.pywebview.api.set_app_setting("low_battery_threshold", val);
      panel.querySelectorAll(".low-bat-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      showToast(`Düşük pil eşiği: %${val}`);
    };
  });
}

// Topbar quick theme toggle
document.getElementById("btn-quick-theme").onclick = async () => {
  const nextTheme = currentTheme === "dark" ? "light" : "dark";
  applyThemeToDom(nextTheme, currentAccent);
  await window.pywebview.api.set_app_setting("theme", nextTheme);
  if (activeView === "__settings__") {
    await openSettingsView();
  }
  showToast(nextTheme === "dark" ? "Koyu tema" : "Açık tema");
};

document.getElementById("btn-overview").onclick = openOverviewView;
document.getElementById("btn-mixer").onclick = () => openMixerView(false);
document.getElementById("btn-profiles").onclick = openProfilesView;
document.getElementById("btn-discovery").onclick = openDiscoveryView;
document.getElementById("btn-settings").onclick = openSettingsView;
const _btnRescanEl = document.getElementById("btn-rescan");
if (_btnRescanEl) _btnRescanEl.onclick = () => loadDevices(true);
const _btnSpatialEl = document.getElementById("btn-spatial");
if (_btnSpatialEl) _btnSpatialEl.onclick = () => window.pywebview.api.open_url("ms-settings:sound");

let latestUpdateInfo = null;
let _updatePollTimer = null;

function showSidebarUpdateButton(res) {
  latestUpdateInfo = res;
  const btn = document.getElementById("btn-sidebar-update");
  const lbl = document.getElementById("lbl-sidebar-update");
  if (btn && lbl) {
    lbl.textContent = `${t("sidebar_update_avail")} (v${res.latest_version})`;
    btn.classList.remove("hidden");
    btn.onclick = async () => {
      await openSettingsView();
      const card = document.getElementById("card-settings-update");
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.classList.add("card-highlight-pulse");
        setTimeout(() => card.classList.remove("card-highlight-pulse"), 1800);
      }
    };
  }
  // If user is already viewing Settings when background check discovers an update, reveal the green button live
  const btnInstall = document.getElementById("btn-install-upd");
  const lblInstall = document.getElementById("lbl-install-upd");
  const stEl = document.getElementById("lbl-manual-upd-status");
  if (btnInstall) {
    btnInstall.classList.remove("hidden");
    if (lblInstall) lblInstall.textContent = `${t("settings_install_btn")} (v${res.latest_version})`;
  }
  if (stEl && res.current_version && res.latest_version) {
    stEl.textContent = `v${res.current_version} → v${res.latest_version}`;
  }
}

function renderUpdateProgressState(prog) {
  const wrap = document.getElementById("upd-progress-wrap");
  const stageEl = document.getElementById("upd-progress-stage");
  const statsEl = document.getElementById("upd-progress-stats");
  const fillEl = document.getElementById("upd-progress-fill");
  const btnInstall = document.getElementById("btn-install-upd");
  const btnCheck = document.getElementById("btn-manual-check-upd");
  if (!wrap || !prog || prog.state === "idle") return;

  wrap.classList.remove("hidden");
  const msgRaw = prog.message || "Güncelleniyor...";
  if (stageEl) {
    stageEl.textContent = (window.currentLang === "en" && window.translateTextToEn)
      ? window.translateTextToEn(msgRaw)
      : msgRaw;
  }
  if (fillEl) {
    fillEl.style.width = `${Math.max(4, Math.min(100, prog.percent || 0))}%`;
    fillEl.classList.toggle("error", prog.state === "error");
  }
  if (statsEl) {
    if (prog.state === "error") {
      statsEl.textContent = window.currentLang === "en" ? "Error" : "Hata";
    } else if (prog.state === "downloading" && prog.total_mb > 0) {
      statsEl.textContent = window.currentLang === "en"
        ? `${prog.percent}% · ${prog.downloaded_mb} / ${prog.total_mb} MB (${prog.speed_mbps} MB/s)`
        : `%${prog.percent} · ${prog.downloaded_mb} / ${prog.total_mb} MB (${prog.speed_mbps} MB/s)`;
    } else {
      statsEl.textContent = window.currentLang === "en" ? `${prog.percent || 0}%` : `%${prog.percent || 0}`;
    }
  }

  const busy = ["downloading", "verifying", "extracting", "applying"].includes(prog.state);
  if (btnInstall) btnInstall.disabled = busy;
  if (btnCheck) btnCheck.disabled = busy;
}

async function syncUpdateProgressUi() {
  try {
    const prog = await window.pywebview.api.get_update_progress();
    if (prog && prog.state && prog.state !== "idle") {
      renderUpdateProgressState(prog);
      if (["downloading", "verifying", "extracting", "applying"].includes(prog.state) && !_updatePollTimer) {
        startUpdateProgressPolling();
      }
    }
  } catch (_) {}
}

function startUpdateProgressPolling() {
  if (_updatePollTimer) clearInterval(_updatePollTimer);
  _updatePollTimer = setInterval(async () => {
    try {
      const prog = await window.pywebview.api.get_update_progress();
      renderUpdateProgressState(prog);
      if (prog && prog.state === "error") {
        clearInterval(_updatePollTimer);
        _updatePollTimer = null;
        showToast(prog.error || "Güncelleme başarısız");
      }
    } catch (_) {}
  }, 150);
}

async function startHybridUpdateFlow() {
  if (!latestUpdateInfo || (!latestUpdateInfo.setup_url && !latestUpdateInfo.download_url)) {
    if (latestUpdateInfo && latestUpdateInfo.html_url) {
      window.pywebview.api.open_url(latestUpdateInfo.html_url);
    }
    return;
  }
  const btnInstall = document.getElementById("btn-install-upd");
  const btnCheck = document.getElementById("btn-manual-check-upd");
  if (btnInstall) btnInstall.disabled = true;
  if (btnCheck) btnCheck.disabled = true;

  const res = await window.pywebview.api.start_app_update(
    latestUpdateInfo.setup_url || null,
    latestUpdateInfo.download_url || null,
    latestUpdateInfo.latest_version || "",
    latestUpdateInfo.sha256_setup || null,
    latestUpdateInfo.sha256_zip || null
  );
  if (!res || !res.ok) {
    if (btnInstall) btnInstall.disabled = false;
    if (btnCheck) btnCheck.disabled = false;
    showToast(res?.error === "GitHub / SHA-256" ? t("update_unverified") : (res?.error || "Güncelleme başlatılamadı"));
    return;
  }
  startUpdateProgressPolling();
}

let _lastUpdateCheckTs = 0;
async function checkStartupUpdateBadge() {
  _lastUpdateCheckTs = Date.now();
  try {
    const res = await window.pywebview.api.check_app_update(null);
    if (res && res.ok && res.update_available) {
      showSidebarUpdateButton(res);
    }
  } catch (_) {}
}

window.addEventListener("pywebviewready", async () => {
  await initThemeFromConfig();
  await loadDevices();
  startBatteryAutoRefresh();
  try {
    const justUpd = await window.pywebview.api.consume_just_updated();
    if (justUpd && justUpd.to) {
      showToast(`Perixis v${justUpd.to} ${t("updated_toast")}`);
    }
  } catch (_) {}
  setTimeout(checkStartupUpdateBadge, 2000);
  // Periodically check every 5 minutes so running apps see newly published updates automatically
  setInterval(checkStartupUpdateBadge, 5 * 60 * 1000);
});

window.addEventListener("focus", () => {
  if (Date.now() - _lastUpdateCheckTs > 60 * 1000) {
    checkStartupUpdateBadge();
  }
});
