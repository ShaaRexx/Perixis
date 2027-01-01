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
