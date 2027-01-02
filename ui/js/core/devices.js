let devices = [];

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

async function onConnectionsChanged({changed, devices: current}) {
  batteryRequest++;
  for (const id of changed) delete cachedBatteries[id];
  devices = current;
  renderSidebar();
  if (activeView === "__overview__") return openOverviewView();
  if (activeView === "__discovery__") refreshConnectedSupport();
  if (activeView === "__profiles__") {
    document.querySelectorAll(".profile-preview[open]").forEach(refreshProfilePreview);
  }
  // Keep in-progress edits in settings, profiles, discovery and the mixer.
  if (activeView?.startsWith("__")) return;
  if (!devices.length) return loadDevices();
  if (!devices.some(d => d.id === activeView)) return selectDevice(devices[0].id);
  if (changed.includes(activeView)) return selectDevice(activeView);
}

async function loadDevices(rescan = false) {
  stopRecorders();
  const listEl = document.getElementById("device-list");
  batteryRequest++;
  if (!sidebarRows.size) listEl.textContent = t("scanning");
  try {
    devices = rescan ? await window.pywebview.api.scan_devices() : await window.pywebview.api.current_devices();
  } catch (err) {
    if (sidebarRows.size) return showToast(t("device_failed"));
    listEl.innerHTML = `<div class="loading-hint">Tarama hatası.</div>`;
    return;
  }

  if (!sidebarRows.size) listEl.textContent = "";
  if (rescan) cachedBatteries = Object.create(null);
  if (!devices.length) {
    panelRequest++;
    activeView = null;
    document.getElementById("active-device-name").textContent = t("no_devices_title");
    document.getElementById("active-device-meta").textContent = "";
    renderSidebar();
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
        devices = await window.pywebview.api.scan_devices();
        showToast(t("toast_rescanned"));
        await loadDevices();
      };
    }
    const btnEmpty = document.getElementById("btn-empty-discovery");
    if (btnEmpty) btnEmpty.onclick = openDiscoveryView;
    return;
  }

  refreshVisibleProductImages();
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
  await refreshAllBatteries();
}

let panelRequest = 0;
async function selectDevice(deviceId) {
  const request = ++panelRequest;
  const isCurrent = () => activeView === deviceId && request === panelRequest;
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
    if (!isCurrent()) return;
    panel.innerHTML = `<div class="card"><div class="card-title">Bağlantı Hatası</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }

  // Guard against user clicking another tab while awaiting
  if (!isCurrent()) return;

  if (!state || (state.error && !(state.id && state.capabilities))) {
    panel.innerHTML = `<div class="card"><div class="card-title">Cihaz Okunamadı</div><p class="muted">${escapeHtml((state && state.error) || "Bilinmeyen hata")}</p></div>`;
    return;
  }

  if (state.support) dev.support = state.support;
  if (state.battery) patchBattery(deviceId, state.battery);
  if (state.ok === false) showToast(t("device_failed"));
  try {
    const render = await loadDevicePanel(dev, state);
    if (isCurrent()) render(panel, dev, state);
  } catch (error) {
    if (!isCurrent()) return;
    console.error(error);
    panel.innerHTML = `<div class="card" role="alert">${t("panel_load_failed")}
      <button class="btn-secondary">${t("panel_retry")}</button></div>`;
    panel.querySelector("button").onclick = () => selectDevice(deviceId);
  }
}
