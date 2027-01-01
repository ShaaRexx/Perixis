// DualShock 4 and DualSense share USB lighting. Other controls are capability gated.
function renderSonyControls(state) {
  const lightbar = supports(state, "lightbar");
  return {
    lighting: (lightbar || supports(state, "player_leds")) && (() => `
      <div class="card-header">
        <div class="card-title">${lightbar ? "LIGHTBAR RGB" : "AYDINLATMA"}</div>
        ${lightbar ? `<span id="gp-hex-pill" class="hex-pill" style="background: ${escapeHtml(state.lightbar || "#38bdf8")};">${escapeHtml((state.lightbar || "#38bdf8").toUpperCase())}</span>` : ""}
      </div>
      ${lightbar ? `
        <div class="rgb-row">
          <span style="font-size: 12.5px; font-weight: 600;">Lightbar Rengi</span>
          <input id="gp-lightbar-color" type="color" value="${escapeHtml(state.lightbar || "#38bdf8")}" />
        </div>
      ` : ""}
    `),
    player_leds: () => `
      <div class="control-row">
        <div class="control-label"><span>Player LED Göstergesi</span></div>
        <div class="pill-group">
          ${[0, 1, 2, 3, 4].map((n) => `<button class="pill gp-pled-btn ${Number(state.player_leds ?? 1) === n ? "active" : ""}" data-n="${n}">${n === 0 ? "Kapalı" : `${n} LED`}</button>`).join("")}
        </div>
      </div>
    `,
    triggers: () => `
      <div class="card-header"><div class="card-title">TETİK AYARLARI</div></div>
      <div class="control-row">
        <div class="control-label"><span>Adaptive Triggers (L2 / R2)</span></div>
        <div class="pill-group">
          ${[["off", "Kapalı"], ["resistance", "Direnç"], ["weapon", "Silah Tetiği"]].map(([m, l]) => `
            <button class="pill gp-trig-btn ${(state.trigger_mode || "off") === m ? "active" : ""}" data-mode="${m}">${l}</button>
          `).join("")}
        </div>
      </div>
    `
  };
}

function wireSonyControls(panel, dev, write) {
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
