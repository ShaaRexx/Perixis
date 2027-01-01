// History comes from the regular monitor snapshot, never a second HID scan.
function renderBatteryHistory(history, rules) {
  if (!history.length) return `<p class="muted">${t("history_empty")}</p>`;
  return history.map(({id, name, points, seconds, available, remaining_min}, idx) => {
    const rule = rules[id] || {};
    const [, pct, charging] = points[points.length - 1];
    const status = !available ? t("standby") : charging ? t("battery_charging") :
      remaining_min == null ? t("history_learning") :
        t("history_remaining").replace("{duration}", batteryDuration(remaining_min));
    const time = stamp => new Date(stamp * 1000).toLocaleString(window.currentLang === "en" ? "en-GB" : "tr-TR",
      {month:"short", day:"numeric", hour:"2-digit", minute:"2-digit"});
    return `<div class="sub-box history-device" data-history="${idx}">
      <div class="control-label">
        <strong>${escapeHtml(name)}</strong><span class="badge">${available ? pct + "%" : "—"}</span>
      </div>
      <div class="muted">${escapeHtml(status)} · ${t("history_usage")} ${batteryDuration(Math.floor(seconds / 60))}</div>
      <div class="history-bars" aria-label="${t("history_levels")}">
        ${points.map(([stamp, level, plugged]) =>
          `<span style="height:${Math.max(2,level)}%" class="${plugged ? "charging" : ""}"
            title="${escapeHtml(time(stamp))} · ${level}%${plugged ? " · " + t("battery_charging") : ""}"></span>`).join("")}
      </div>
      <div class="control-label muted"><span>${time(points[0][0])}</span>
        <span>${points.length > 1 ? time(points[points.length-1][0]) : ""}</span></div>
      <div class="pill-group">
        <select class="field-input" aria-label="${t("settings_low_bat")}" style="width:auto">
          <option value="">${t("history_default")}</option>
          ${[0,5,10,15,20,25,30].map(v => `<option value="${v}" ${rule.threshold === v ? "selected" : ""}>${v ? t("settings_low_bat") + " · " + v + "%" : t("history_off")}</option>`).join("")}
        </select>
        <label class="pill"><input type="checkbox" ${rule.full ? "checked" : ""} /> ${t("history_full")}</label>
      </div>
    </div>`;
  }).join("");
}

function wireBatteryHistory(panel, history) {
  for (const row of panel.querySelectorAll("[data-history]")) {
    const select = row.querySelector("select");
    const full = row.querySelector("input");
    const item = history[Number(row.dataset.history)];
    let saved = [select.value, full.checked];
    select.onchange = full.onchange = async () => {
      select.disabled = full.disabled = true;
      try {
        const result = await window.pywebview.api.set_battery_rule(
          item.id, select.value === "" ? null : Number(select.value), full.checked);
        if (!result?.ok) throw Error();
        saved = [select.value, full.checked];
      } catch (_) {
        [select.value, full.checked] = saved;
        showToast(t("device_failed"));
      } finally {
        select.disabled = full.disabled = false;
      }
    };
  }
}
