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

/* ============================================================
   Logitech G733 Panel
   ============================================================ */
function renderG733Panel(panel, state, dev = {id:"logitech-g733", category:"headset", brand:"Logitech"}) {
  const write = deviceWriter(panel, state, () => renderG733Panel(panel, state, dev));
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
  const batBadge = headsetBatteryLabel(bat);
  const topCfg = rgb[1] || rgb["1"] || { mode: "fixed", color: "#00e5ff", brightness: 100, speed: 2000 };
  const botCfg = rgb[0] || rgb["0"] || { mode: "fixed", color: "#7c3aed", brightness: 100, speed: 2000 };
  const topGlow = topCfg.mode === "off" ? "transparent" : `${safeRgb(topCfg.color, "#00e5ff")}44`;
  const botGlow = botCfg.mode === "off" ? "transparent" : `${safeRgb(botCfg.color, "#7c3aed")}44`;

  if (state.colorway) currentG733Colorway = state.colorway;
  panel.innerHTML = `
    ${renderDeviceHero(dev, "g733", {
      title: "LOGITECH G733 LIGHTSPEED",
      glow: topGlow, bottomGlow: botGlow,
      picker: `<div class="colorway-bar" title="Kulaklık Gövde Rengi">
        <span class="colorway-label">Gövde Rengi</span>
        ${G733_COLORWAYS.map((cw) => `
          <button class="colorway-dot ${currentG733Colorway === cw.id ? "active" : ""}" data-cw="${cw.id}" title="${cw.label}" style="background: ${cw.swatch};"></button>
        `).join("")}
      </div>`,
      callouts: supports(state, "rgb") ? `<div class="oled-callouts">
        <div class="callout-pill">
          <span id="callout-dot-1" class="callout-dot" style="background: ${escapeHtml(topCfg.mode === "off" ? "#52525b" : (safeRgb(topCfg.color, "#00e5ff")))}; color: ${escapeHtml(safeRgb(topCfg.color, "#00e5ff"))};"></span>
          <span>Üst</span>
        </div>
        <div class="callout-pill">
          <span id="callout-dot-0" class="callout-dot" style="background: ${escapeHtml(botCfg.mode === "off" ? "#52525b" : (safeRgb(botCfg.color, "#7c3aed")))}; color: ${escapeHtml(safeRgb(botCfg.color, "#7c3aed"))};"></span>
          <span>Alt</span>
        </div>
      </div>` : ""
    })}

    <!-- Telemetry Strip -->
    <div class="telemetry-strip">
      <div class="telemetry-pill">🔋 <strong id="g733-bat-badge">${escapeHtml(batBadge)}</strong></div>
      <div class="telemetry-pill">⚡ <strong id="g733-bat-volt" title="${t("battery_adc")}">${bat.voltage_mv ? `${escapeHtml(bat.voltage_mv)} mV` : "Beklemede"}</strong></div>
      ${audio.matched_endpoint ? `<div class="telemetry-pill">🔊 Ses: <strong data-channel-status="out">${audio.output_muted ? t("mixer_muted") : escapeHtml(audio.output_volume ?? 0) + "%"}</strong></div>` : ""}
      ${audio.mic_matched_endpoint ? `<div class="telemetry-pill">🎙️ Mikrofon: <strong data-channel-status="mic">${audio.mic_muted ? "Sessizde" : `%${escapeHtml(audio.mic_volume ?? 0)}`}</strong></div>` : ""}
      ${supports(state, "sidetone") ? `<div class="telemetry-pill">🎧 Sidetone: <strong id="g733-hero-side">${escapeHtml(state.sidetone ?? 0)}%</strong></div>` : ""}
    </div>

    ${renderDeviceLayout("headset", state, {
      audio: () => `
        <div class="card-header">
          <div class="card-title">SES & MİKROFON</div>
        </div>

        ${renderAudioChannels(state, "rng")}
      `,
      sidetone: () => `
        <div class="control-row">
          <div class="control-label">
            <span>Sidetone · <strong id="lbl-sidetone" class="tabular">${escapeHtml(state.sidetone ?? 0)}%</strong></span>
          </div>
          <input id="rng-sidetone" type="range" min="0" max="100" value="${escapeHtml(state.sidetone ?? 0)}" />
        </div>
      `,
      eq: () => renderEqualizer(gains, "10-Bant Donanımsal Pro EQ"),
      rgb: () => `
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
      `,
      battery: () => `
        <div class="card-header">
          <div class="card-title">PİL DURUMU</div>
          <span data-battery-percent class="badge green">${batPct != null ? `%${escapeHtml(batPct)}` : "—"}</span>
        </div>
        <div class="battery-bar-wrap">
          <div id="g733-bat-fill" class="battery-bar-fill" style="width: ${Number(batPct ?? 0)}%"></div>
        </div>
        <div class="muted" id="g733-estimate">${escapeHtml(headsetEstimate(batPct, bat))}</div>
      `
    })}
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

  const audioCommands = {
    out_vol: value => window.pywebview.api.g733_set_volume(value),
    out_mute: value => window.pywebview.api.g733_set_mute(value),
    mic_vol: value => window.pywebview.api.g733_set_mic_volume(value),
    mic_mute: value => window.pywebview.api.g733_set_mic_mute(value),
  };
  wireAudioChannels(panel, async (key, value) => {
    if (!await write(audioCommands[key](value))) return false;
    const messages = {
      out_vol: `Ses: %${value}`, mic_vol: `Mikrofon: %${value}`,
      out_mute: value ? "Hoparlör sessize alındı" : "Hoparlör açıldı",
      mic_mute: value ? "Mikrofon sessize alındı" : "Mikrofon açıldı",
    };
    showToast(messages[key]);
    return true;
  });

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
    const heroEl = document.getElementById("g733-hero");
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

  if (supports(state, "eq")) {
    wireEqualizer(panel, gains, values => write(window.pywebview.api.g733_set_eq(values)), " dB", dev, state);
  }
}
