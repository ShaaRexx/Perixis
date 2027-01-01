function lightingPanel({targets = [], scene, power} = {}) {
  if (!targets.length && !scene?.ids.length) return "";
  const selected = scene?.ids ?? targets.map(d => d.id);
  return `<section class="card" id="lighting-sync">
    <div class="card-header">
      <div class="card-title">${t("sync_title")}</div>
      <span class="badge" id="sync-count"></span>
    </div>
    <div class="pill-group">${targets.map(({id,name},i) =>
      `<button class="pill" data-lamp="${i}" aria-pressed="${selected.includes(id)}">${escapeHtml(name)}</button>`).join("")}</div>
    <div class="muted">${t("sync_hint")}${selected.some(k => !targets.some(d => d.id === k)) ? " " + t("sync_absent") : ""}</div>
    <div class="grid-2" id="sync-options">
      <div class="pill-group">
        <input type="color" aria-label="${t("sync_color")}" value="${escapeHtml(scene?.color || "#38bdf8")}">
        ${["fixed","breathing","cycle","off"].map(m => `<button class="pill" data-effect="${m}">${t("prof_rgb_"+m)}</button>`).join("")}
      </div>
      <label><span class="control-label">${t("prof_brightness")}<strong></strong></span>
        <input type="range" min="1" max="100" value="${escapeHtml(scene?.brightness ?? 80)}">
      </label>
    </div>
    <label><input type="checkbox" id="sync-profile" ${scene?.follow ? "checked" : ""}> ${t("sync_profile")}</label>
    ${power ? `<label><input type="checkbox" id="sync-sleep" ${scene?.sleep ? "checked" : ""}> ${t("sync_sleep")}</label>` : ""}
    <div class="control-label"><span role="status"></span><button class="btn-primary"></button></div>
  </section>`;
}

function bindLightingPanel({targets, scene}) {
  const root = document.getElementById("lighting-sync");
  if (!root) return;
  const find = s => root.querySelector(s);
  const devices = [...root.querySelectorAll("[data-lamp]")];
  const effects = [...root.querySelectorAll("[data-effect]")];
  const selected = () => devices.filter(b => b.ariaPressed === "true").map(b => targets[b.dataset.lamp]);
  const color = find("[type=color]"), brightness = find("[type=range]");
  const apply = find(".btn-primary"), status = find("[role=status]");
  let mode = scene?.mode || "fixed";
  function render() {
    const group = selected();
    const allowed = m => group.length && group.every(d => d.modes.includes(m));
    if (!allowed(mode)) mode = "fixed";
    for (const b of devices) b.classList.toggle("active", b.ariaPressed === "true");
    for (const b of effects) {
      b.hidden = !allowed(b.dataset.effect);
      b.classList.toggle("active", mode === b.dataset.effect);
      b.ariaPressed = String(mode === b.dataset.effect);
    }
    find("#sync-count").textContent = group.length + " / " + targets.length;
    find("strong").textContent = brightness.value + "%";
    color.disabled = mode === "cycle" || mode === "off" || !group.length;
    brightness.disabled = mode === "off" || !group.length;
    for (const b of root.querySelectorAll("[type=checkbox]")) b.disabled = !group.length;
    apply.textContent = t(group.length ? "sync_apply" : "sync_clear");
    status.textContent = "";
  }
  for (const b of devices) b.onclick = () => { b.ariaPressed = String(b.ariaPressed !== "true"); render(); };
  for (const b of effects) b.onclick = () => { mode = b.dataset.effect; render(); };
  root.oninput = render;
  apply.onclick = async () => {
    const ids = selected().map(d => d.id);
    const values = {ids, mode, color:color.value, brightness:Number(brightness.value),
      follow:!!ids.length && find("#sync-profile").checked, sleep:!!ids.length && !!find("#sync-sleep")?.checked};
    apply.disabled = true;
    root.inert = true;
    try {
      const r = await window.pywebview.api.apply_lighting(values);
      const failed = targets.filter(d => r.failed?.includes(d.id)).map(d => d.name);
      status.textContent = t(r.ok ? (ids.length ? "sync_done" : "sync_cleared") :
        r.temporary ? "sync_busy" : "sync_error") + " " + failed.join(", ");
    } catch { status.textContent = t("sync_error"); }
    finally { root.inert = false; apply.disabled = false; }
  };
  render();
}
