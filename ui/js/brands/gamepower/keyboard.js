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

/* ============================================================
   Gamepower Keyboard Panel
   ============================================================ */
function renderGamepowerPanel(panel, dev, state) {
  panel.innerHTML = `
    ${renderDeviceHero(dev, "kb", {
      title: "GAMEPOWER MEKANİK KLAVYE",
      callouts: supports(state, "game_mode") ? `<div class="oled-callouts">
        <div class="callout-pill">
          <span id="kb-callout-dot" class="callout-dot" style="background: ${state.win_key_lock ? "#22c55e" : "var(--muted)"}; color: ${state.win_key_lock ? "#22c55e" : "var(--muted)"};"></span>
          <span id="kb-hero-lock">Oyun Modu: ${state.win_key_lock ? "Açık" : "Kapalı"}</span>
        </div>
      </div>` : ""
    })}

    <div class="telemetry-strip">
      <div class="telemetry-pill">⌨️ Kontrolcü: <strong>Sino Wealth</strong></div>
      <div class="telemetry-pill">🔌 Durum: <strong>USB Bağlı</strong></div>
      ${supports(state, "game_mode") ? `<div class="telemetry-pill">🎮 Win Kilidi: <strong id="kb-lock-status">${state.win_key_lock ? "Aktif" : "Kapalı"}</strong></div>` : ""}
    </div>

    ${renderDeviceLayout("keyboard", state, {
      game_mode: () => `
        <div class="card-header">
          <div class="card-title">Oyun Modu (Windows Tuşu Kilidi)</div>
          <span id="kb-lock-badge" class="badge ${state.win_key_lock ? "green" : ""}">
            ${state.win_key_lock ? "Açık" : "Kapalı"}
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
      `,
      media: () => `
        <div class="card-header">
          <div class="card-title">Hızlı Medya Kontrolleri</div>
          <span class="badge">Sistem</span>
        </div>
        <p class="muted" style="line-height: 1.5;">Spotify, YouTube veya tarayıcıdaki medyayı tek tıkla kontrol et.</p>
        <div class="pill-group" style="margin-top: auto;">
          ${renderKeyboardMedia(true)}
        </div>
      `,
      keyboard_test: keyboardTestPanel,
      info: () => `
        <div class="card-header">
          <div class="card-title">Donanım Bilgisi</div>
          <span class="badge green">Bağlı</span>
        </div>
        <p class="muted" style="line-height: 1.6;">
          USB Ürün Adı: <strong>${escapeHtml(state.usb_product || "Gaming KB")}</strong> (${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}) · Sino Wealth kontrolcü.<br/>
          Bu model driver'sız olduğu için dahili aydınlatma klavye üzerindeki <code>Fn</code> kombinasyonlarıyla yönetilir.
        </p>
      `
    })}
  `;

  wireDeviceHero(panel, dev, "kb");
  wireKeyboardTest(panel);

  const winLock = document.getElementById("chk-kb-winlock");
  if (winLock) winLock.onchange = async (e) => {
    const res = await window.pywebview.api.kb_set_win_key_lock(e.target.checked);
    if (!res.ok) {
      e.target.checked = !e.target.checked;
      return showToast(t("device_failed"));
    }
    if (!winLock.isConnected) return;
    const badge = document.getElementById("kb-lock-badge");
    badge.textContent = res.win_key_lock ? "Açık" : "Kapalı";
    badge.className = `badge ${res.win_key_lock ? "green" : ""}`;
    const heroLock = document.getElementById("kb-hero-lock");
    setText(heroLock, "Oyun Modu: " + (res.win_key_lock ? "Açık" : "Kapalı"));
    setText(document.getElementById("kb-lock-status"), res.win_key_lock ? "Aktif" : "Kapalı");
    const dot = document.getElementById("kb-callout-dot");
    if (dot) dot.style.background = dot.style.color = res.win_key_lock ? "#22c55e" : "var(--muted)";
    const stagePrev = document.getElementById("kb-stage-preview");
    if (stagePrev) stagePrev.innerHTML = buildKeyboardStageSvg(res.win_key_lock);
    showToast(res.win_key_lock ? "Windows tuşu kilitlendi" : "Windows tuşu kilidi açıldı");
  };

  wireKeyboardMedia(panel, async (action, label) => {
    const result = await window.pywebview.api.kb_media(action);
    showToast(result?.ok ? `Medya: ${label}` : t("device_failed"));
  });
}
