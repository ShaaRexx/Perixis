/* Perixis — Mixer state, notifications and refresh timers
 * Uses Windows CoreAudio registry change push events for instant
 * zero-polling output/input device switching, plus smart session refresh.
 */
let _mixerPollTimer = null;
let _mixerDragging = false;
let _mixerLoading = false;
let _lastMixerSig = "";

function stopMixerAutoRefresh() {
  if (_mixerPollTimer) {
    clearInterval(_mixerPollTimer);
    _mixerPollTimer = null;
  }
}

// Push callback invoked by Python AudioEndpointWatcher (registry change)
// whenever Windows default speaker/microphone changes or a device is plugged/unplugged
let _audioEventTimer = null;
window.onAudioDevicesChanged = function () {
  _lastMixerSig = "";
  if (_audioEventTimer) clearTimeout(_audioEventTimer);
  _audioEventTimer = setTimeout(() => {
    const active = document.activeElement;
    if (active && active.tagName === "SELECT") return;
    if (typeof activeView !== "undefined" && activeView === "__mixer__" && !_mixerDragging) {
      openMixerView(true);
    }
  }, 400);
};

function _shortAudioLabel(fullName, fallback) {
  const s = (fullName || "").trim();
  if (!s) return fallback;
  return s.length > 26 ? s.slice(0, 24) + "…" : s;
}
