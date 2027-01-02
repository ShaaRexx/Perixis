function renderGamepadPanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderGamepadPanel(panel, dev, state));
  const bat = state.battery || {};
  const hasSonyControls = needsSonyControls(state);

  panel.innerHTML = `
    ${renderDeviceHero(dev, "gp")}

    <div class="telemetry-strip">
      <div class="telemetry-pill">🎮 <strong>${escapeHtml(dev.name)}</strong></div>
      <div class="telemetry-pill">🔋 <strong data-battery-label>${escapeHtml(batteryLabel(bat, bat.charging ? t("battery_plugged") : t("connected")))}</strong></div>
      <div class="telemetry-pill">🏷️ <strong>${escapeHtml(dev.brand)}</strong></div>
    </div>

    ${renderDeviceLayout("gamepad", state, {
      input_test: inputTestPanel,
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
  if (supports(state, "input_test")) wireInputTest(panel, dev);
  if (hasSonyControls) wireSonyControls(panel, dev, write);
}

const padButtons = {1:"↑", 2:"↓", 4:"←", 8:"→", 16:"Start", 32:"Back", 64:"LS", 128:"RS",
  256:"LB", 512:"RB", 4096:"A", 8192:"B", 16384:"X", 32768:"Y"};

function inputTestPanel() {
  return `<div class="card-header">
      <div class="card-title">${t("pad_title")}</div>
      <button class="pill" id="gp-start">${t("pad_start")}</button>
    </div>
    <div class="pill-group gp-keys">${Object.entries(padButtons).map(([bit,name]) =>
      `<span class="pill" data-bit="${bit}">${name}</span>`).join("")}</div>
    <div class="gp-axes">${["L","R"].map(side => `
      <div><div class="gp-stick"><i></i></div><div>
        <output>${side} · 0 / 0</output>
        <div class="gp-radius">${t("pad_radius")} · <b>0%</b></div>
        <div class="gp-trigger">${side}T <progress max="255" value="0"></progress><span>0%</span></div>
      </div></div>`).join("")}</div>
    <div class="pill-group">
      <button type="button" class="pill" hidden id="gp-rest">${t("pad_rest")}</button>
      <output id="gp-result"></output>
    </div>
    <div class="muted" id="gp-note">${t("pad_hint")}</div>`;
}

function stickDistance(x = 0, y = 0) {
  return Math.min(1, Math.hypot(x / (x < 0 ? 32768 : 32767), y / (y < 0 ? 32768 : 32767)));
}

function stickRestMeasurement() {
  let samples = 0;
  const totals = [0, 0], peaks = [0, 0];
  return ({lx, ly, rx, ry}) => {
    const distances = [stickDistance(lx, ly), stickDistance(rx, ry)];
    distances.forEach((d, i) => {
      totals[i] += d;
      peaks[i] = Math.max(peaks[i], d);
    });
    if (++samples < 40) return null;
    const percent = n => (100 * n).toFixed(1) + "%";
    return totals.map((sum, i) => (i ? "R " : "L ") +
      percent(sum / samples) + " / " + percent(peaks[i])).join(" · ");
  };
}

function wireInputTest(panel, dev) {
  const button = panel.querySelector("#gp-start");
  if (!button) return;
  const note = panel.querySelector("#gp-note");
  const buttons = panel.querySelectorAll("[data-bit]");
  const sides = [...panel.querySelectorAll(".gp-axes > div")].map(el => ({
    dot:el.querySelector("i"), text:el.querySelector("output"), bar:el.querySelector("progress"),
    level:el.querySelector("span"), radius:el.querySelector(".gp-radius b")
  }));
  function draw({buttons:mask=0, lx=0, ly=0, rx=0, ry=0, lt=0, rt=0}) {
    for (const b of buttons) b.classList.toggle("active", !!(mask & Number(b.dataset.bit)));
    for (const [i, key, x, y, trigger] of [[0,"L",lx,ly,lt],[1,"R",rx,ry,rt]]) {
      const {dot,text,bar,level,radius} = sides[i];
      const distance = stickDistance(x, y);
      setText(radius, Math.round(distance * 1000) / 10 + "%");
      dot.style.transform = `translate(${x/2048}px,${-y/2048}px)`;
      setText(text, `${key} · ${x} / ${y}`);
      if (bar.value !== trigger) bar.value = trigger;
      setText(level, Math.round(100 * trigger / 255) + "%");
    }
  }
  const rest = panel.querySelector("#gp-rest");
  const result = panel.querySelector("#gp-result");
  let running = null;
  button.onclick = () => {
    if (running) return running();
    stopRecorders();
    let timer, packet = null, measure = null;
    rest.hidden = rest.disabled = false;
    result.textContent = "";
    rest.onclick = () => {
      rest.disabled = true;
      result.textContent = t("pad_release");
      measure = stickRestMeasurement();
    };
    const until = performance.now() + 60000;
    function stop() {
      clearTimeout(timer);
      rest.hidden = true;
      rest.onclick = null;
      if (measure) result.textContent = "";
      window.removeEventListener("blur", stop);
      document.removeEventListener("visibilitychange", stop);
      if (activeRecorderCleanup === stop) activeRecorderCleanup = null;
      running = null;
      button.textContent = t("pad_start");
      note.textContent = t("pad_hint");
      draw({});
    }
    async function sample() {
      if (running !== stop) return;
      if (!button.isConnected || document.hidden || performance.now() >= until) return stop();
      let data;
      try { data = await window.pywebview.api.gamepad_inputs(dev.id); } catch {}
      if (running !== stop) return;
      if (!data?.ok) {
        stop();
        note.textContent = t("pad_lost");
        return;
      }
      if (measure) {
        const summary = measure(data);
        if (summary) {
          result.textContent = t("pad_stats") + " · " + summary;
          measure = null;
          rest.disabled = false;
        }
      }
      if (data.packet !== packet) {
        draw(data);
        packet = data.packet;
      }
      timer = setTimeout(sample, 50);
    }
    running = activeRecorderCleanup = stop;
    window.addEventListener("blur", stop);
    document.addEventListener("visibilitychange", stop);
    button.textContent = t("pad_stop");
    note.textContent = t("pad_live");
    sample();
  };
}
