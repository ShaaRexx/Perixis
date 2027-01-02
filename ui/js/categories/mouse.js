function renderFamilyMousePanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderFamilyMousePanel(panel, dev, state));
  const bat = state.battery || {};
  const pct = bat.available && bat.percent != null ? bat.percent : null;
  const has = (key) => supports(state, key);
  const windowsControls = has("pointer_speed") || !state.capabilities;
  const hasSlots = has("dpi_slot");
  const pollList = has("polling_rate") ? state.polling_rates || [] : [];
  const hasSensor = ["lod", "motion_sync", "ripple", "angle_snap", "debounce"].some(has);
  const canWrite = has("dpi") || pollList.length > 0 || hasSensor;
  const dpiSlots = Array.isArray(state.dpi_slots) ? state.dpi_slots : [];
  const dpiChoices = state.dpi_choices || [];
  const indexed = dpiChoices.length > 1;
  const dpiValue = value => indexed ? dpiChoices[Number(value)] : Number(value);
  const maxDpi = Number(state.max_dpi || 26000);
  const activeSlot = state.active_dpi_slot != null ? Number(state.active_dpi_slot) : 0;
  const activeDpiVal = state.dpi ?? dpiSlots.find((s) => s.slot === activeSlot)?.dpi ?? null;

  panel.innerHTML = `
    ${renderDeviceHero(dev, "fm")}

    <div class="telemetry-strip">
      <div class="telemetry-pill">🔋 <strong data-battery-label>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : t("connected")}</strong></div>
      ${(has("dpi") || has("dpi_read")) && activeDpiVal != null ? `<div class="telemetry-pill">🎯 DPI: <strong id="fm-dpi-pill" data-active-dpi>${escapeHtml(activeDpiVal)}</strong></div>` : ""}
      ${canWrite ? `
      ${has("polling_rate") && state.polling_hz != null ? `<div class="telemetry-pill">⚡ Polling: <strong id="fm-poll-pill" data-polling-rate>${escapeHtml(state.polling_hz)} Hz</strong></div>` : ""}
      ${has("lod") && state.hw_synced !== false ? `<div class="telemetry-pill">📏 LOD: <strong id="fm-lod-pill">${escapeHtml(state.lod_mm ?? 1)} mm</strong></div>` : ""}
      ${has("debounce") && state.hw_synced !== false ? `<div class="telemetry-pill">⏱️ Debounce: <strong id="fm-deb-pill">${escapeHtml(state.debounce_ms ?? 2)} ms</strong></div>` : ""}
      ` : `<span class="muted">${t("mouse_read_only")}</span>`}
    </div>

    ${renderDeviceLayout("mouse", state, {
      dpi: has("dpi") && (() => `
        <div class="card-header">
          <div class="card-title">${hasSlots ? (dpiSlots.length ? `${dpiSlots.length} Kademeli DPI Kontrolü` : "DPI Kontrolü") : "Donanım DPI Kontrolü"}</div>
          <span class="badge accent">${escapeHtml(dev.brand)}</span>
        </div>
        ${hasSlots ? (dpiSlots.length ? `
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${renderDpiStages(dpiSlots, activeSlot, maxDpi)}
          </div>
        ` : `
          <div class="sub-box" style="display: flex; flex-direction: column; gap: 10px; align-items: flex-start;">
            <span class="muted">${window.currentLang === "en" ? "Mouse is asleep or did not reply — move the mouse and refresh to load live DPI stages." : "Fare uyku modunda veya yanıt vermedi — canlı DPI profillerini okumak için fareyi hareket ettirip yenileyin."}</span>
            <button id="fm-dpi-refresh" class="btn-secondary">↻ ${window.currentLang === "en" ? "Refresh" : "Yenile"}</button>
          </div>
        `) : `
          <div class="control-row">
            <div class="control-label"><span>DPI</span><strong id="fm-dpi-lbl">${escapeHtml(state.dpi ?? 800)} DPI</strong></div>
            <input id="fm-dpi" type="range" min="${indexed ? 0 : 100}" max="${indexed ? dpiChoices.length - 1 : escapeHtml(maxDpi)}" step="${indexed ? 1 : 50}"
              value="${indexed ? dpiChoices.indexOf(state.dpi) : escapeHtml(Math.min(maxDpi, state.dpi ?? 800))}"
              aria-label="DPI" aria-valuetext="${escapeHtml(state.dpi ?? 800)} DPI" />
          </div>
        `}
      `),
      sensor: (pollList.length || hasSensor) && (() => `
        <div class="card-header">
          <div class="card-title">Polling Rate & Sensör</div>
          <span id="fm-poll-badge" class="badge accent">${state.polling_hz != null ? `${escapeHtml(state.polling_hz)} Hz` : "—"}</span>
        </div>
        ${pollList.length ? `<div class="control-row">
          <div class="control-label"><span>Polling Rate (Bildirim Hızı)</span></div>
          <div class="pill-group">
            ${renderPollingRates("fm", pollList, state.polling_hz)}
          </div>
        </div>` : ""}
        ${hasSensor ? `
          ${has("lod") ? `<div class="control-row">
            <div class="control-label"><span>Lift-Off Distance (LOD)</span></div>
            <div class="pill-group">
              ${[1, 2].map((mm) => `<button class="pill fm-lod-btn ${Number(state.lod_mm ?? 1) === mm ? "active" : ""}" data-lod="${mm}">${mm} mm</button>`).join("")}
            </div>
          </div>` : ""}
          ${pollList.length ? '<hr class="divider" />' : ""}
        ` : ""}
      `),
      motion_sync: () => `
        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">Motion Sync</span>
          ${renderToggle("fm-motion", Boolean(state.motion_sync))}
        </div>
      `,
      ripple: () => `
        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">Ripple Control</span>
          ${renderToggle("fm-ripple", Boolean(state.ripple))}
        </div>
      `,
      angle_snap: () => `
        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">Angle Snapping</span>
          ${renderToggle("fm-angle", Boolean(state.angle_snap))}
        </div>
      `,
      debounce: () => `
        <div class="control-row">
          <div class="control-label"><span>Debounce Süresi</span><strong id="fm-deb-lbl">${escapeHtml(state.debounce_ms ?? 2)} ms</strong></div>
          <input id="fm-deb" type="range" min="0" max="20" step="1" value="${escapeHtml(state.debounce_ms ?? 2)}" />
        </div>
      `,
      sleep: () => `
        <div class="card-header">
          <div class="card-title">Uyku Zamanlayıcısı</div>
          <span id="fm-sleep-badge" class="badge">${escapeHtml(state.sleep_timer_s ?? 300)} sn</span>
        </div>
        <div class="pill-group">
          ${[[30, "30 sn"], [60, "1 dk"], [180, "3 dk"], [300, "5 dk"], [600, "10 dk"], [900, "15 dk"]].map(([sec, lbl]) => `
            <button class="pill fm-sleep-btn ${Number(state.sleep_timer_s ?? 300) === sec ? "active" : ""}" data-sec="${sec}">${lbl}</button>
          `).join("")}
        </div>
      `,
      windows: windowsControls && (() => `
        <div class="card-header">
          <div class="card-title">Windows Fare Ayarları</div>
          <span class="badge">${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}</span>
        </div>
        <div class="control-row">
          <div class="control-label"><span>İşaretçi Hızı</span><strong id="fm-spd-lbl">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong></div>
          <input id="fm-spd" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
        </div>
        ${supports(state, "enhance_precision") ? `<div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</span>
          ${renderToggle("fm-epp", Boolean(state.enhance_precision))}
        </div>` : ""}
      `),
      macros: '<div id="fm-macro-studio"></div>'
    })}
  `;

  prepareMacroStudio("fm-macro-studio");

  wireDeviceHero(panel, dev, "fm");

  async function writeMouse(kind, value) {
    return Boolean(await write(window.pywebview.api.family_mouse_set(dev.id, kind, value)));
  }

  const dpiRefreshBtn = panel.querySelector("#fm-dpi-refresh");
  if (dpiRefreshBtn) {
    dpiRefreshBtn.onclick = () => selectDevice(dev.id);
  }

  if (hasSlots) {
    wireDpiStages(panel, activeSlot, {
      save: (slot, dpi) => writeMouse("dpi_slot", {slot, dpi}),
      activate: slot => writeMouse("switch_slot", slot),
    });
  } else {
    const dpiSl = document.getElementById("fm-dpi");
    if (dpiSl) {
      dpiSl.oninput = (e) => {
        const dpi = dpiValue(e.target.value);
        document.getElementById("fm-dpi-lbl").textContent = dpi + " DPI";
        dpiSl.setAttribute("aria-valuetext", dpi + " DPI");
        setText(document.getElementById("fm-dpi-pill"), String(dpi));
      };
      dpiSl.onchange = async (e) => {
        const dpi = dpiValue(e.target.value);
        if (!await writeMouse("dpi", dpi)) return;
        showToast(dpi + " DPI");
      };
    }
  }
  if (hasSensor) {
    panel.querySelectorAll(".fm-lod-btn").forEach((btn) => {
      btn.onclick = async () => {
        const mm = Number(btn.dataset.lod);
        if (!await writeMouse("lod", mm)) return;
        panel.querySelectorAll(".fm-lod-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        setText(document.getElementById("fm-lod-pill"), `${mm} mm`);
        showToast(`LOD: ${mm} mm`);
      };
    });
    if (has("motion_sync")) document.getElementById("fm-motion").onchange = (e) => writeMouse("motion_sync", e.target.checked);
    if (has("ripple")) document.getElementById("fm-ripple").onchange = (e) => writeMouse("ripple", e.target.checked);
    if (has("angle_snap")) document.getElementById("fm-angle").onchange = (e) => writeMouse("angle_snap", e.target.checked);
    const deb = document.getElementById("fm-deb");
    if (deb) deb.oninput = (e) => {
      document.getElementById("fm-deb-lbl").textContent = `${e.target.value} ms`;
      setText(document.getElementById("fm-deb-pill"), `${e.target.value} ms`);
    };
    if (deb) deb.onchange = (e) => writeMouse("debounce", Number(e.target.value));
  }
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
  wirePollingRates(panel, "fm", hz => writeMouse("polling", hz));
  if (!windowsControls) return;
  document.getElementById("fm-spd").oninput = (e) => (document.getElementById("fm-spd-lbl").textContent = `${e.target.value} / 20`);
  document.getElementById("fm-spd").onchange = (e) => write(window.pywebview.api.family_mouse_set(dev.id, "speed", Number(e.target.value)));
  if (supports(state, "enhance_precision")) document.getElementById("fm-epp").onchange = (e) => write(window.pywebview.api.family_mouse_set(dev.id, "epp", e.target.checked));
}
