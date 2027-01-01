let activeView = null;
function updateNavActiveStates() {
  const ov = document.getElementById("btn-overview");
  if (ov) ov.classList.toggle("active", activeView === "__overview__");
  const mx = document.getElementById("btn-mixer");
  if (mx) mx.classList.toggle("active", activeView === "__mixer__");
  document.getElementById("btn-profiles").classList.toggle("active", activeView === "__profiles__");
  const disc = document.getElementById("btn-discovery");
  if (disc) disc.classList.toggle("active", activeView === "__discovery__");
  document.getElementById("btn-settings").classList.toggle("active", activeView === "__settings__");
}

let recorderView = null;
let activeRecorderCleanup = null;
function stopRecorders() {
  macroObserver?.disconnect();
  if (typeof stopMacroRecording === "function") stopMacroRecording();
  activeRecorderCleanup?.();
}
