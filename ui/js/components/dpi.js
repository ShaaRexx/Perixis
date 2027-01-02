// Both W1 and multi-stage family mice supply their own hardware limits and writes.
function renderDpiStages(slots, activeSlot, maxDpi) {
  return slots.map(({slot, dpi}) => `
    <div class="sub-box" id="dpi-stage-${escapeHtml(slot)}" style="border-color: ${slot === activeSlot ? "var(--accent)" : "var(--border)"};">
      <div class="control-label">
        <span><strong>Kademe ${escapeHtml(slot + 1)}</strong> · <strong id="dpi-value-${escapeHtml(slot)}">${escapeHtml(dpi)} DPI</strong></span>
        <button class="pill dpi-activate ${slot === activeSlot ? "active" : ""}" data-slot="${escapeHtml(slot)}">
          ${slot === activeSlot ? "Aktif" : "Aktif Yap"}
        </button>
      </div>
      <input class="fm-slot-sl" data-slot="${escapeHtml(slot)}" type="range" min="50" aria-label="${t("prof_stage")} ${escapeHtml(slot+1)} DPI" max="${escapeHtml(maxDpi)}" step="50" value="${Math.min(maxDpi, dpi)}" />
    </div>
  `).join("");
}

function wireDpiStages(panel, activeSlot, {save, activate}) {
  const sliders = panel.querySelectorAll(".fm-slot-sl");
  const buttons = panel.querySelectorAll(".dpi-activate");
  const current = panel.querySelector("[data-active-dpi]");
  sliders.forEach(slider => {
    const slot = Number(slider.dataset.slot);
    slider.oninput = () => {
      setText(panel.querySelector("#dpi-value-" + slot), slider.value + " DPI");
      if (slot === activeSlot) setText(current, slider.value);
    };
    slider.onchange = async () => {
      const dpi = Number(slider.value);
      if (await save(slot, dpi)) showToast(`Kademe ${slot + 1}: ${dpi} DPI`);
    };
  });
  function selectStage(slot) {
    activeSlot = slot;
    const slider = panel.querySelector(`.fm-slot-sl[data-slot="${slot}"]`);
    if (slider) setText(current, slider.value);
    setText(panel.querySelector("[data-active-stage]"), t("prof_stage") + " " + (slot + 1));
    buttons.forEach(other => {
      const active = Number(other.dataset.slot) === slot;
      other.classList.toggle("active", active);
      setText(other, t(active ? "badge_active" : "dpi_activate"));
      const box = other.closest(".sub-box");
      if (box) box.style.borderColor = active ? "var(--accent)" : "var(--border)";
    });
  }
  buttons.forEach(btn => {
    btn.onclick = async () => {
      const slot = Number(btn.dataset.slot);
      if (!await activate(slot)) return;
      selectStage(slot);
      showToast(`Aktif kademe: ${slot + 1}`);
    };
  });
  return selectStage;
}
