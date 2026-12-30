"""Windows CoreAudio manager for headset output and microphone volume/mute."""
from __future__ import annotations

from typing import Any

import comtypes
from comtypes import CLSCTX_ALL
from pycaw.pycaw import (
    AudioUtilities,
    EDataFlow,
    ERole,
    IAudioEndpointVolume,
)


def _find_endpoint_volume(name_substring: str, data_flow: int):
    """Find an audio endpoint whose friendly name matches name_substring."""
    comtypes.CoInitialize()
    enumerator = AudioUtilities.GetDeviceEnumerator()
    collection = enumerator.EnumAudioEndpoints(data_flow, 1)  # DEVICE_STATE_ACTIVE = 1
    count = collection.GetCount()

    target_device = None
    for i in range(count):
        dev = collection.Item(i)
        wrapped = AudioUtilities.CreateDevice(dev)
        friendly = (wrapped.FriendlyName or "").lower()
        if name_substring.lower() in friendly:
            target_device = dev
            break

    if target_device is None:
        # Fallback to default endpoint
        target_device = enumerator.GetDefaultAudioEndpoint(data_flow, ERole.eMultimedia.value)

    interface = target_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return interface.QueryInterface(IAudioEndpointVolume)


class AudioManager:
    """Controls Windows volume & mute for a specific headset's speaker and mic."""

    def __init__(self, device_name_hint: str = "G733"):
        self.device_name_hint = device_name_hint

    def get_audio_state(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "output_volume": None,
            "output_muted": False,
            "mic_volume": None,
            "mic_muted": False,
        }
        try:
            out_vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eRender.value)
            result["output_volume"] = round(out_vol.GetMasterVolumeLevelScalar() * 100)
            result["output_muted"] = bool(out_vol.GetMute())
        except Exception as exc:
            result["output_error"] = str(exc)

        try:
            mic_vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eCapture.value)
            result["mic_volume"] = round(mic_vol.GetMasterVolumeLevelScalar() * 100)
            result["mic_muted"] = bool(mic_vol.GetMute())
        except Exception as exc:
            result["mic_error"] = str(exc)

        return result

    def set_output_volume(self, percent: int) -> dict[str, Any]:
        clamped = max(0, min(100, int(percent)))
        vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eRender.value)
        vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
        return {"output_volume": clamped}

    def set_output_mute(self, muted: bool) -> dict[str, Any]:
        vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eRender.value)
        vol.SetMute(1 if muted else 0, None)
        return {"output_muted": bool(muted)}

    def set_mic_volume(self, percent: int) -> dict[str, Any]:
        clamped = max(0, min(100, int(percent)))
        vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eCapture.value)
        vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
        return {"mic_volume": clamped}

    def set_mic_mute(self, muted: bool) -> dict[str, Any]:
        vol = _find_endpoint_volume(self.device_name_hint, EDataFlow.eCapture.value)
        vol.SetMute(1 if muted else 0, None)
        return {"mic_muted": bool(muted)}


NOISY_AUDIO_PROCESSES = {
    "perixis.exe",
    "idle",
    "system",
    "audiodg.exe",
    "lghub_agent.exe",
    "lghub_system_tray.exe",
    "nvcontainer.exe",
    "textinputhost.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "runtimebroker.exe",
    "steamwebhelper.exe",
}


def get_app_audio_sessions() -> list[dict[str, Any]]:
    """List active Windows applications playing audio (filtering out noisy background system services)."""
    comtypes.CoInitialize()
    sessions = AudioUtilities.GetAllSessions()
    grouped: dict[str, dict[str, Any]] = {}
    for s in sessions:
        if s.Process is None:
            continue
        try:
            pname = s.Process.name()
            if not pname or pname.lower() in NOISY_AUDIO_PROCESSES:
                continue
            ctrl = s.SimpleAudioVolume
            vol = round(ctrl.GetMasterVolume() * 100)
            muted = bool(ctrl.GetMute())
            key = pname.lower()
            if key not in grouped:
                display = pname[:-4] if pname.lower().endswith(".exe") else pname
                grouped[key] = {
                    "process": pname,
                    "name": display.capitalize() if display.islower() else display,
                    "volume": vol,
                    "muted": muted,
                }
        except Exception:
            continue
    return sorted(grouped.values(), key=lambda x: x["name"].lower())


def set_app_audio_volume(process_name: str, percent: int) -> dict[str, Any]:
    """Set volume (0-100) for all audio sessions belonging to process_name."""
    comtypes.CoInitialize()
    clamped = max(0, min(100, int(percent)))
    target = process_name.lower()
    updated = 0
    for s in AudioUtilities.GetAllSessions():
        if s.Process and s.Process.name().lower() == target:
            try:
                s.SimpleAudioVolume.SetMasterVolume(clamped / 100.0, None)
                updated += 1
            except Exception:
                pass
    return {"ok": updated > 0, "process": process_name, "volume": clamped}


def set_app_audio_mute(process_name: str, muted: bool) -> dict[str, Any]:
    """Mute or unmute all audio sessions belonging to process_name."""
    comtypes.CoInitialize()
    target = process_name.lower()
    updated = 0
    for s in AudioUtilities.GetAllSessions():
        if s.Process and s.Process.name().lower() == target:
            try:
                s.SimpleAudioVolume.SetMute(1 if muted else 0, None)
                updated += 1
            except Exception:
                pass
    return {"ok": updated > 0, "process": process_name, "muted": bool(muted)}
