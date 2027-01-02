let cachedBatteries = Object.create(null);

let batteryRequest = 0;

function batteryLabel(b, fallback) {
  if (!b?.available && b?.last_percent != null) return t("battery_last") + " %" + b.last_percent;
  if (b?.available && b.level) return t("battery_" + b.level);
  if (b?.wireless_receiver) return t("battery_receiver");
  if (b?.wired) return t("battery_wired");
  return b?.available && b.percent != null ? `%${b.percent}${b.charging ? " ⚡" : ""}` : fallback;
}

function patchBattery(id, bat) {
  const previous = cachedBatteries[id];
  if (previous && !("remaining_min" in bat) && previous.percent === bat.percent && previous.charging === bat.charging) bat = {...bat, remaining_min:previous.remaining_min};
  if (previous && ["available","percent","charging","voltage_mv","remaining_min","level","wired","wireless_receiver","last_percent"].every(k => previous[k] === bat[k])) return;
  cachedBatteries[id] = bat;
  const row = sidebarRows.get(id);
  if (row) updateRow(row, devices.find(d => d.id === id));
  if (activeView === "__overview__") {
    for (const card of document.querySelectorAll(".ov-dyn-card")) {
      if (card.dataset.devId !== id) continue;
      const badge = card.querySelector(".badge");
      setText(badge, batteryLabel(bat, t(id === "logitech-g733" ? "standby" : "connected")));
      badge.classList.toggle("green", !!bat.available || id !== "logitech-g733");
    }
  }
  if (activeView !== id) return;
  const pct = bat.available ? bat.percent : null;
  const panel = document.getElementById("device-panel");
  const fill = panel.querySelector(".battery-bar-fill");
  if (fill && fill.style.width !== `${pct ?? 0}%`) fill.style.width = `${pct ?? 0}%`;
  setText(panel.querySelector("[data-battery-percent]"), pct == null ?
    (id === "logitech-g733" ? "—" : t("connected")) : `%${pct}`);
  setText(panel.querySelector("[data-battery-label]"), batteryLabel(bat,
    bat.charging ? t("battery_plugged") : t("connected")));
  if (id === "wraith-w1") setText(document.getElementById("w1-bat-badge"), batteryLabel(bat, "—"));
  if (id === "logitech-g733") {
    setText(document.getElementById("g733-bat-badge"), headsetBatteryLabel(bat));
    setText(document.getElementById("g733-bat-volt"), bat.voltage_mv ? `${bat.voltage_mv} mV` : t("standby"));
    setText(document.getElementById("g733-estimate"), headsetEstimate(pct, bat));
  }
}

function headsetBatteryLabel(b) {
  return b.available && b.percent != null ? `%${b.percent}${b.charging ? " · " + t("battery_charging") : ""}` : t("standby");
}

function batteryDuration(minutes) {
  return Math.floor(minutes / 60) + t("history_h") + " " + (minutes % 60) + t("history_m");
}

function headsetEstimate(pct, bat = cachedBatteries["logitech-g733"]) {
  if (pct == null) return t("standby");
  if (bat?.charging) return t("battery_charging");
  return bat?.remaining_min == null ? t("history_learning") :
    t("history_remaining").replace("{duration}", batteryDuration(bat.remaining_min));
}

window.onBatterySnapshot = function(snapshot) {
  batteryRequest++;
  for (const {id} of devices) {
    if (snapshot[id] || cachedBatteries[id]) patchBattery(id, snapshot[id] || {available:false});
  }
};

async function refreshAllBatteries() {
  const request = ++batteryRequest;
  try {
    const snapshot = await window.pywebview.api.get_all_batteries();
    if (request === batteryRequest) window.onBatterySnapshot(snapshot);
  } catch (_) { /* The next monitor notification will retry. */ }
}

// Status is pushed by the receiver on physical changes. No JS polling timer.
window.onW1Status = status => {
  if (!devices.some(d => d.id === "wraith-w1")) return;
  if (status.battery_available) patchBattery("wraith-w1", {
    available:true, percent:status.battery_percent, charging:status.charging
  });
  if (activeView === "wraith-w1") {
    document.getElementById("w1-bat-badge")?.onW1Stage?.(status.active_dpi_slot);
  }
};
