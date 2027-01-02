function renderGenericDevicePanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderGenericDevicePanel(panel, dev, state));
  let heading = "DONANIM BİLGİSİ";
  let control = "info";
  const cat = dev.category || "other";

  let controlsHtml = `<div class="muted">Bu USB cihaz genel modda bağlı. Geliştirici raporunu kullanarak tam donanım protokolü eklenebilir.</div>`;
  if (cat === "headset" && supports(state, "audio") && state.audio) {
    control = "audio";
    heading = "SES & MİKROFON";
    controlsHtml = renderAudioChannels(state, "gen");
  } else if (cat === "mouse" && supports(state, "pointer_speed")) {
    control = "windows";
    heading = "Windows Fare Ayarları";
    controlsHtml = `
      <div class="control-row">
        <div class="control-label"><span>Windows İşaretçi Hızı</span><strong id="gen-spd-lbl">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong></div>
        <input id="gen-spd" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
      </div>
      ${supports(state, "enhance_precision") ? `<div class="switch-row">
        <span style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</span>
        ${renderToggle("gen-epp", Boolean(state.enhance_precision))}
      </div>` : ""}
    `;
  } else if (cat === "keyboard" && supports(state, "game_mode")) {
    control = "game_mode";
    heading = "Oyun Modu (Windows Tuşu Kilidi)";
    controlsHtml = `<div class="switch-row">
      <span>Sol & Sağ Windows Tuşlarını Kilitle</span>
      ${renderToggle("gen-winlock", Boolean(state.win_key_lock))}
    </div>`;
  }

  const parts = {};
  const mediaOnly = cat === "keyboard" && supports(state, "media_keys") && control === "info";
  if (!mediaOnly) {
    parts[control] = `
      <div class="card-header"><div class="card-title">${heading}</div></div>
      ${controlsHtml}`;
  }
  if (cat === "keyboard") {
    parts.keyboard_test = keyboardTestPanel;
    parts.media = () => `
      <div class="card-header"><div class="card-title">Hızlı Medya Kontrolleri</div></div>
      <div class="pill-group">${renderKeyboardMedia()}</div>`;
  }
  if (control === "windows") parts.macros = '<div id="gen-macro-studio"></div>';

  panel.innerHTML = `
    ${renderDeviceHero(dev, "gen")}

    <div class="telemetry-strip">
      <span class="badge green">${t("connected")}</span>
      <span class="telemetry-pill">${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}</span>
      <button id="btn-remove-manual" class="btn-ghost">${t("ov_remove_device")}</button>
    </div>
    ${renderDeviceLayout(layoutRegistry.has(cat) ? cat : "generic", state, parts)}
  `;

  wireDeviceHero(panel, dev, "gen");
  if (cat === "keyboard") wireKeyboardTest(panel);
  if (cat === "mouse" && supports(state, "pointer_speed")) {
    prepareMacroStudio("gen-macro-studio");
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
    wireAudioChannels(panel, (key, value) => write(window.pywebview.api.generic_set_audio(dev.id, key, value)));
  } else if (cat === "mouse" && supports(state, "pointer_speed")) {
    document.getElementById("gen-spd").oninput = (e) => (document.getElementById("gen-spd-lbl").textContent = `${e.target.value} / 20`);
    document.getElementById("gen-spd").onchange = (e) => write(window.pywebview.api.generic_set_mouse(dev.id, "speed", Number(e.target.value)));
    if (supports(state, "enhance_precision")) document.getElementById("gen-epp").onchange = (e) => write(window.pywebview.api.generic_set_mouse(dev.id, "epp", e.target.checked));
  } else if (cat === "keyboard" && supports(state, "game_mode")) {
    document.getElementById("gen-winlock").onchange = (e) => write(window.pywebview.api.generic_set_keyboard(dev.id, "win_lock", e.target.checked));
  }
  if (cat === "keyboard" && supports(state, "media_keys")) {
    wireKeyboardMedia(panel, action => write(window.pywebview.api.generic_set_keyboard(dev.id, "media", action)));
  }
}
