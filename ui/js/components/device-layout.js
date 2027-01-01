// Model extensions supply callouts and lighting without changing the device layout.
function renderDeviceHero(dev, prefix, {title = dev.name, callouts = "", picker, glow, bottomGlow} = {}) {
  const cw = getActiveColorwayObj(dev);
  const top = glow || cw.glow || "rgba(56, 189, 248, .22)";
  const bottom = bottomGlow || "rgba(99, 102, 241, .15)";
  return `
    <div id="${prefix}-hero" class="oled-hero" style="--glow-top:${escapeHtml(top)};--glow-bot:${escapeHtml(bottom)}">
      <div class="oled-hero-glow"></div>
      <div class="oled-hero-header">
        <div class="oled-hero-title">${escapeHtml(title)}</div>
        <div class="oled-hero-sub">${escapeHtml(dev.brand)}</div>
      </div>
      <div class="oled-hero-media">
        <img id="${prefix}-hero-img" data-device-img="${escapeHtml(dev.id)}" data-device-cat="${escapeHtml(dev.category)}"
          class="oled-hero-img" src="${escapeHtml(getDeviceAsset(dev.id, dev.category))}"
          alt="${escapeHtml(title)}" style="filter:${escapeHtml(cw.filter || "none")}" onerror="this.style.display='none'" />
      </div>
      ${callouts}
      ${picker ?? renderColorwayPickerHtml(dev, prefix)}
    </div>`;
}

function wireDeviceHero(panel, dev, prefix) {
  const hero = panel.querySelector("#" + prefix + "-hero");
  const img = panel.querySelector("#" + prefix + "-hero-img");
  wireColorwayPicker(panel, dev, prefix, cw => {
    if (hero) hero.style.setProperty("--glow-top", cw.glow || "rgba(56, 189, 248, .22)");
    if (img) img.style.filter = cw.filter || "none";
  });
}
