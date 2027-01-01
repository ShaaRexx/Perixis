function renderGamepadPanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderGamepadPanel(panel, dev, state));
  const bat = state.battery || {};
  const pct = bat.available && bat.percent != null ? bat.percent : null;
  const hasSonyControls = needsSonyControls(state);

  panel.innerHTML = `
    ${renderDeviceHero(dev, "gp")}

    <div class="telemetry-strip">
      <div class="telemetry-pill">🎮 <strong>${escapeHtml(dev.name)}</strong></div>
      <div class="telemetry-pill">🔋 <strong data-battery-label>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : (bat.charging ? "Kablolu / Şarj" : "Bağlı")}</strong></div>
      <div class="telemetry-pill">🏷️ <strong>${escapeHtml(dev.brand)}</strong></div>
    </div>

    ${renderDeviceLayout("gamepad", state, {
      vibration: () => `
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
      `,
      ...(hasSonyControls ? renderSonyControls(state) : {}),
      info: !hasSonyControls && (() => `
        <div class="card-header">
          <div class="card-title">DONANIM BİLGİSİ</div>
          <span class="badge green">Bağlı</span>
        </div>
        <p class="muted" style="line-height: 1.6;">
          Kimlik: <code>${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}</code> · Marka: <strong>${escapeHtml(dev.brand)}</strong><br/>
          Windows XInput / HID oyun kumandası olarak algılandı.
        </p>
      `)
    })}
  `;

  wireDeviceHero(panel, dev, "gp");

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
  if (hasSonyControls) wireSonyControls(panel, dev, write);
}
