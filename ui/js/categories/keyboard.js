// Windows media controls shared by model-specific and generic keyboard panels.
function renderKeyboardMedia(includeMute = false) {
  return `
    <button class="btn-secondary kb-media-btn" data-action="prev">Önceki</button>
    <button class="btn-primary kb-media-btn" data-action="play_pause">Oynat / Duraklat</button>
    <button class="btn-secondary kb-media-btn" data-action="next">Sonraki</button>
    ${includeMute ? '<button class="btn-ghost kb-media-btn" data-action="mute">Sessiz</button>' : ""}
  `;
}

function wireKeyboardMedia(panel, send) {
  panel.querySelectorAll(".kb-media-btn").forEach(btn => {
    btn.onclick = () => send(btn.dataset.action, btn.textContent.trim());
  });
}

// Focused WebView only. Show physical codes while held, never text or a key history.
function keyboardTestPanel() {
  return `<div class="card-header">
    <div class="card-title">${t("kb_test")}</div>
    <span class="badge" id="kb-count">0</span>
  </div>
  <button type="button" id="kb-test" class="btn-secondary">${t("pad_start")}</button>
  <span class="muted">${t("kb_peak")} · <b id="kb-peak">0</b></span>
  <div class="muted" id="kb-help">${t("kb_hint")}</div>`;
}

function wireKeyboardTest(panel) {
  const target = panel.querySelector("#kb-test");
  if (!target) return;
  const count = panel.querySelector("#kb-count");
  const peak = panel.querySelector("#kb-peak");
  const down = new Set();
  let timer;
  function stop() {
    clearTimeout(timer);
    window.removeEventListener("blur", stop);
    document.removeEventListener("visibilitychange", stop);
    target.onkeydown = target.onkeyup = target.onblur = null;
    target.textContent = t("pad_start");
    count.textContent = "0";
    down.clear();
    if (activeRecorderCleanup === stop) activeRecorderCleanup = null;
  }
  function update(event) {
    if (event.code === "Tab") return;
    if (event.code === "Escape") return stop();
    event.preventDefault();
    if (!event.code || event.repeat) return;
    if (event.type === "keydown") down.add(event.code);
    else down.delete(event.code);
    setText(count, String(down.size));
    if (down.size > Number(peak.textContent)) setText(peak, String(down.size));
    setText(target, down.size ? [...down].join(" + ") : t("kb_live"));
  }
  target.onclick = () => {
    if (activeRecorderCleanup === stop) return stop();
    stopRecorders();
    setText(peak, "0");
    target.focus({preventScroll:true});
    activeRecorderCleanup = stop;
    target.onkeydown = target.onkeyup = update;
    target.onblur = stop;
    target.textContent = t("kb_live");
    window.addEventListener("blur", stop);
    document.addEventListener("visibilitychange", stop);
    timer = setTimeout(stop, 60000);
  };
}
