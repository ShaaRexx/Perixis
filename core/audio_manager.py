"""Windows CoreAudio manager for headset output, microphone volume/mute,
active audio endpoint listing/switching, and event-driven default-device notifications.

All COM / pycaw operations are serialized onto ONE dedicated STA worker thread
so .NET / pywebview ThreadPool threads NEVER invoke comtypes / MMDevApi.dll
concurrently (preventing 0xC0000409 / 0xC0000005 crashes during device switches).
"""
from __future__ import annotations

import ctypes
import queue
import re
from concurrent.futures import Future
import threading
import time
import winreg
from ctypes import HRESULT, POINTER, c_int, c_uint, c_void_p, c_wchar_p
from typing import Any, Callable, TypeVar

import comtypes
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, IUnknown
from pycaw.pycaw import (
    AudioUtilities,
    EDataFlow,
    ERole,
    IAudioEndpointVolume,
)

T = TypeVar("T")

# Windows IPolicyConfig interface for switching default audio endpoints
CLSID_PolicyConfigClient = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")


class IPolicyConfig(IUnknown):
    _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetMixFormat", (["in"], c_wchar_p, "pszDeviceName"), (["out"], POINTER(c_void_p), "ppFormat")),
        COMMETHOD([], HRESULT, "GetDeviceFormat", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_int, "bDefault"), (["out"], POINTER(c_void_p), "ppFormat")),
        COMMETHOD([], HRESULT, "ResetDeviceFormat", (["in"], c_wchar_p, "pszDeviceName")),
        COMMETHOD([], HRESULT, "SetDeviceFormat", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_void_p, "pEndpointFormat"), (["in"], c_void_p, "pMixFormat")),
        COMMETHOD([], HRESULT, "GetProcessingPeriod", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_int, "bDefault"), (["out"], POINTER(c_void_p), "pmftDefaultPeriod"), (["out"], POINTER(c_void_p), "pmftMinimumPeriod")),
        COMMETHOD([], HRESULT, "SetProcessingPeriod", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_void_p, "pmftPeriod")),
        COMMETHOD([], HRESULT, "GetShareMode", (["in"], c_wchar_p, "pszDeviceName"), (["out"], POINTER(c_void_p), "pMode")),
        COMMETHOD([], HRESULT, "SetShareMode", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_void_p, "pMode")),
        COMMETHOD([], HRESULT, "GetPropertyValue", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_void_p, "key"), (["out"], POINTER(c_void_p), "pv")),
        COMMETHOD([], HRESULT, "SetPropertyValue", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_void_p, "key"), (["in"], c_void_p, "pv")),
        COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_uint, "role")),
        COMMETHOD([], HRESULT, "SetEndpointVisibility", (["in"], c_wchar_p, "pszDeviceName"), (["in"], c_int, "bVisible")),
    ]


class _AudioSTAActor:
    """Single dedicated COM STA thread executing all CoreAudio calls sequentially."""

    def __init__(self) -> None:
        self._q = queue.Queue()
        self._lock = threading.Lock()
        self._thread = None
        self._closed = False
        self._current = None

    def _loop(self):
        comtypes.CoInitialize()
        try:
            while (item := self._q.get()) is not None:
                fn, future, expired = item
                if not future.set_running_or_notify_cancel():
                    continue
                self._current = expired
                try:
                    self.check_active()
                    future.set_result(fn())
                except Exception as exc:
                    future.set_exception(exc)
                finally:
                    self._current = None
        finally:
            comtypes.CoUninitialize()

    def check_active(self):
        if self._closed or (self._current and self._current.is_set()):
            raise TimeoutError("CoreAudio STA timeout")

    def call(self, fn: Callable[[], T], timeout=8.0) -> T:
        if threading.current_thread() is self._thread:
            self.check_active()
            return fn()
        future, expired = Future(), threading.Event()
        with self._lock:
            if self._closed:
                raise RuntimeError("CoreAudio stopped")
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, daemon=True, name="PerixisAudioSTA")
                self._thread.start()
            self._q.put((fn, future, expired))
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            expired.set()
            future.cancel()
            raise TimeoutError("CoreAudio STA timeout") from None

    def stop(self):
        with self._lock:
            self._closed = True
            self._q.put(None)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)


_AUDIO_STA = _AudioSTAActor()


def _get_default_endpoint_volume_sta(data_flow: int):
    enumerator = AudioUtilities.GetDeviceEnumerator()
    target_device = enumerator.GetDefaultAudioEndpoint(data_flow, ERole.eMultimedia.value)
    interface = target_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return interface.QueryInterface(IAudioEndpointVolume)


_AUDIO_HW_PROP_KEYS = (
    "{B3F8FA53-0004-438E-9003-51A46E139BFC} 2",
    "{80F111C3-B103-42E1-AFB6-DB7A6FA8BE1F} 0",
    "{233164C8-1B2C-4C7D-BC68-B671687A2567} 1",
)


def _endpoint_hw_blob(wrapped: Any) -> str:
    """Safely extract lowercased Windows MMDevice USB hardware/instance IDs."""
    props = getattr(wrapped, "properties", None)
    if not isinstance(props, dict):
        return ""
    parts = [str(props.get(k) or "") for k in _AUDIO_HW_PROP_KEYS]
    return " ".join(p for p in parts if p).lower()


def _find_endpoint_volume_sta(
    name_substring: str | list[str] | tuple[str, ...],
    data_flow: int,
    endpoint_id=None,
    vendor_id: int | None = None,
    product_id: int | None = None,
):
    enumerator = AudioUtilities.GetDeviceEnumerator()
    collection = enumerator.EnumAudioEndpoints(data_flow, 1)
    endpoints = []
    for i in range(collection.GetCount()):
        dev = collection.Item(i)
        wrapped = AudioUtilities.CreateDevice(dev)
        wid = wrapped.id
        name = wrapped.FriendlyName or ""
        hw_blob = _endpoint_hw_blob(wrapped)
        endpoints.append((dev, wid, name, hw_blob))

    # 1. Exact pinned endpoint ID match
    if endpoint_id:
        matches = [(d, wid, n) for d, wid, n, _ in endpoints if wid == endpoint_id]
        if len(matches) != 1:
            raise LookupError("ENDPOINT_NOT_MATCHED")
        target, identity, name = matches[0]
        interface = target.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return interface.QueryInterface(IAudioEndpointVolume), identity, name

    # 2. Hardware-exact USB VID/PID match via Windows MMDevice properties
    pool = endpoints
    if vendor_id is not None and product_id is not None:
        token = f"vid_{int(vendor_id):04x}&pid_{int(product_id):04x}"
        vid_matches = [ep for ep in endpoints if token in ep[3]]
        if len(vid_matches) == 1:
            target, identity, name, _ = vid_matches[0]
            interface = target.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            return interface.QueryInterface(IAudioEndpointVolume), identity, name
        if not vid_matches:
            # Name matching must never override a different USB hardware identity.
            pool = [ep for ep in endpoints if not re.search(r"vid_[0-9a-f]{4}&pid_[0-9a-f]{4}", ep[3])]
        if len(vid_matches) > 1:
            # Disambiguate multi-endpoint USB headsets (e.g. Game/Chat) using name hints
            pool = vid_matches

    # 3. Prioritized unique name-hint match
    raw_hints = [name_substring] if isinstance(name_substring, str) else list(name_substring or [])
    hints: list[str] = []
    for h in raw_hints:
        cleaned = str(h or "").strip().casefold()
        if cleaned and cleaned not in hints:
            hints.append(cleaned)

    for hint in hints:
        model = re.compile(r"(?<![a-z0-9])" + re.escape(hint) + r"(?![a-z0-9])")
        matches = [(d, wid, n) for d, wid, n, _ in pool if model.search(n.casefold())]
        if len(matches) == 1:
            target, identity, name = matches[0]
            interface = target.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            return interface.QueryInterface(IAudioEndpointVolume), identity, name

    raise LookupError("ENDPOINT_NOT_MATCHED")


def _list_audio_endpoints_sta() -> dict[str, Any]:
    enumerator = AudioUtilities.GetDeviceEnumerator()

    def _collect(data_flow: int) -> tuple[list[dict[str, Any]], str, str]:
        default_id = ""
        default_name = ""
        try:
            def_dev = AudioUtilities.CreateDevice(
                enumerator.GetDefaultAudioEndpoint(data_flow, ERole.eMultimedia.value)
            )
            default_id = def_dev.id or ""
            default_name = def_dev.FriendlyName or ""
        except Exception:
            pass

        items: list[dict[str, Any]] = []
        try:
            collection = enumerator.EnumAudioEndpoints(data_flow, 1)  # DEVICE_STATE_ACTIVE
            for i in range(collection.GetCount()):
                try:
                    w = AudioUtilities.CreateDevice(collection.Item(i))
                    dev_id = w.id or ""
                    name = (w.FriendlyName or "").strip()
                    if not dev_id or not name:
                        continue
                    items.append(
                        {
                            "id": dev_id,
                            "name": name,
                            "is_default": dev_id == default_id,
                        }
                    )
                except Exception:
                    continue
        except Exception:
            pass
        return items, default_id, default_name

    outputs, def_out_id, def_out_name = _collect(EDataFlow.eRender.value)
    inputs, def_in_id, def_in_name = _collect(EDataFlow.eCapture.value)
    return {
        "outputs": outputs,
        "inputs": inputs,
        "default_output_id": def_out_id,
        "default_output_name": def_out_name,
        "default_input_id": def_in_id,
        "default_input_name": def_in_name,
    }


def list_audio_endpoints() -> dict[str, Any]:
    """List all active Windows output (render) and input (capture) devices with default flags."""
    return _AUDIO_STA.call(_list_audio_endpoints_sta)


def set_default_audio_endpoint(device_id: str) -> dict[str, Any]:
    """Switch Windows default audio endpoint (output or input) across all roles on the STA thread."""
    if not device_id:
        return {"ok": False, "error": "Cihaz kimliği boş"}

    def _do() -> dict[str, Any]:
        policy = comtypes.CoCreateInstance(
            CLSID_PolicyConfigClient, interface=IPolicyConfig, clsctx=CLSCTX_ALL
        )
        for role in (0, 1, 2):
            _AUDIO_STA.check_active()
            policy.SetDefaultEndpoint(device_id, role)
        return {"ok": True, "device_id": device_id}

    try:
        return _AUDIO_STA.call(_do)
    except Exception as exc:
        return {"ok": False, "error": f"Ses cihazı değiştirilemedi: {exc}"}


def _get_default_audio_state_sta() -> dict[str, Any]:
    result: dict[str, Any] = {
        "output_volume": 50,
        "output_muted": False,
        "mic_volume": 80,
        "mic_muted": False,
    }
    try:
        out_vol = _get_default_endpoint_volume_sta(EDataFlow.eRender.value)
        result["output_volume"] = round(out_vol.GetMasterVolumeLevelScalar() * 100)
        result["output_muted"] = bool(out_vol.GetMute())
    except Exception as exc:
        result["output_error"] = str(exc)

    try:
        mic_vol = _get_default_endpoint_volume_sta(EDataFlow.eCapture.value)
        result["mic_volume"] = round(mic_vol.GetMasterVolumeLevelScalar() * 100)
        result["mic_muted"] = bool(mic_vol.GetMute())
    except Exception as exc:
        result["mic_error"] = str(exc)

    return result


def get_default_audio_state() -> dict[str, Any]:
    """Read volume/mute state for Windows' active default output & input devices."""
    return _AUDIO_STA.call(_get_default_audio_state_sta)


def set_default_output_volume(percent: int) -> dict[str, Any]:
    clamped = max(0, min(100, int(percent)))

    def _do():
        vol = _get_default_endpoint_volume_sta(EDataFlow.eRender.value)
        _AUDIO_STA.check_active()
        vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
        return {"output_volume": clamped}

    return _AUDIO_STA.call(_do)


def set_default_output_mute(muted: bool) -> dict[str, Any]:
    def _do():
        vol = _get_default_endpoint_volume_sta(EDataFlow.eRender.value)
        _AUDIO_STA.check_active()
        vol.SetMute(1 if muted else 0, None)
        return {"output_muted": bool(muted)}

    return _AUDIO_STA.call(_do)


def set_default_mic_volume(percent: int) -> dict[str, Any]:
    clamped = max(0, min(100, int(percent)))

    def _do():
        vol = _get_default_endpoint_volume_sta(EDataFlow.eCapture.value)
        _AUDIO_STA.check_active()
        vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
        return {"mic_volume": clamped}

    return _AUDIO_STA.call(_do)


def set_default_mic_mute(muted: bool) -> dict[str, Any]:
    def _do():
        vol = _get_default_endpoint_volume_sta(EDataFlow.eCapture.value)
        _AUDIO_STA.check_active()
        vol.SetMute(1 if muted else 0, None)
        return {"mic_muted": bool(muted)}

    return _AUDIO_STA.call(_do)


class AudioEndpointWatcher:
    """Zero-polling, 100% crash-free Windows audio device change watcher.

    Uses kernel-mode RegNotifyChangeKeyValue on HKLM\\...\\MMDevices\\Audio
    instead of comtypes IMMNotificationClient (which triggers 0xC0000409 /
    0xC0000005 stack corruption in MMDevApi.dll on Python 3.14 x64 when
    Windows passes 20-byte PROPERTYKEY structs by value).
    """

    _MMDEVICES_SUBKEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio"
    _REG_NOTIFY_CHANGE_NAME = 0x00000001
    _REG_NOTIFY_CHANGE_LAST_SET = 0x00000004

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stop_event_handle: int = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="PerixisAudioRegWatcher"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._stop_event_handle:
            try:
                ctypes.windll.kernel32.SetEvent(c_void_p(self._stop_event_handle))
            except Exception:
                pass

        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        advapi32 = ctypes.windll.advapi32
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateEventW.restype = c_void_p
        hkey = None
        h_change = 0
        h_stop = 0
        try:
            hkey = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                self._MMDEVICES_SUBKEY,
                0,
                winreg.KEY_NOTIFY | winreg.KEY_READ,
            )
            h_change = kernel32.CreateEventW(None, False, False, None)
            h_stop = kernel32.CreateEventW(None, True, False, None)
            self._stop_event_handle = h_stop
            handles = (c_void_p * 2)(h_stop, h_change)
            flags = self._REG_NOTIFY_CHANGE_NAME | self._REG_NOTIFY_CHANGE_LAST_SET

            while not self._stop.is_set():
                rc = advapi32.RegNotifyChangeKeyValue(
                    c_void_p(hkey.handle),
                    True,
                    flags,
                    c_void_p(h_change),
                    True,
                )
                if rc != 0:
                    break
                # Blocks in Windows kernel at 0% CPU until either stop or audio device change
                wait_res = kernel32.WaitForMultipleObjects(2, handles, False, 0xFFFFFFFF)
                if wait_res == 0 or self._stop.is_set():
                    break
                if wait_res == 1:
                    # Debounce burst of 3 role writes (eConsole/eMultimedia/eCommunications)
                    time.sleep(0.25)
                    if not self._stop.is_set():
                        try:
                            self._on_change()
                        except Exception:
                            pass
        except Exception:
            pass
        finally:
            self._stop_event_handle = 0
            if hkey is not None:
                try:
                    winreg.CloseKey(hkey)
                except Exception:
                    pass
            if h_change:
                try:
                    kernel32.CloseHandle(c_void_p(h_change))
                except Exception:
                    pass
            if h_stop:
                try:
                    kernel32.CloseHandle(c_void_p(h_stop))
                except Exception:
                    pass


class AudioManager:
    """Controls Windows volume & mute for a specific headset's speaker and mic."""

    def __init__(
        self,
        device_name_hint: str | list[str] | tuple[str, ...] = "G733",
        endpoint_id=None,
        mic_endpoint_id=None,
        vendor_id: int | None = None,
        product_id: int | None = None,
    ):
        self.device_name_hint = device_name_hint
        self.vendor_id = vendor_id
        self.product_id = product_id
        self._ids = {"output": endpoint_id, "mic": mic_endpoint_id}

    def _resolve(self, channel):
        flow = EDataFlow.eRender if channel == "output" else EDataFlow.eCapture
        volume, identity, name = _find_endpoint_volume_sta(
            self.device_name_hint,
            flow.value,
            self._ids[channel],
            vendor_id=self.vendor_id,
            product_id=self.product_id,
        )
        _AUDIO_STA.check_active()
        self._ids[channel] = identity
        return volume, identity, name

    def get_audio_state(self) -> dict[str, Any]:
        def _do():
            result = {}
            for channel in ("output", "mic"):
                prefix = "" if channel == "output" else "mic_"
                result.update({prefix + "matched_endpoint": False, prefix + "endpoint_id": None,
                               prefix + "endpoint_name": None, channel + "_volume": None, channel + "_muted": False})
                try:
                    volume, identity, name = self._resolve(channel)
                    result[channel + "_volume"] = round(volume.GetMasterVolumeLevelScalar() * 100)
                    result[channel + "_muted"] = bool(volume.GetMute())
                    result.update({prefix + "matched_endpoint": True, prefix + "endpoint_id": identity,
                                   prefix + "endpoint_name": name})
                except Exception as exc:
                    result[channel + "_error"] = str(exc)
            return result
        return _AUDIO_STA.call(_do)

    def _write(self, channel, field, value):
        def _do():
            volume, identity, name = self._resolve(channel)
            _AUDIO_STA.check_active()
            if field == "volume":
                volume.SetMasterVolumeLevelScalar(value / 100.0, None)
            else:
                volume.SetMute(int(value), None)
            return {"ok": True, "matched_endpoint": True, "endpoint_id": identity,
                    "endpoint_name": name, f"{channel}_{field}": value}
        try:
            return _AUDIO_STA.call(_do)
        except Exception as exc:
            return {"ok": False, "error": str(exc), "matched_endpoint": False}

    def set_output_volume(self, percent: int):
        return self._write("output", "volume", max(0, min(100, int(percent))))

    def set_output_mute(self, muted: bool):
        return self._write("output", "muted", bool(muted))

    def set_mic_volume(self, percent: int):
        return self._write("mic", "volume", max(0, min(100, int(percent))))

    def set_mic_mute(self, muted: bool):
        return self._write("mic", "muted", bool(muted))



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


def _get_app_audio_sessions_sta() -> list[dict[str, Any]]:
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


def get_app_audio_sessions() -> list[dict[str, Any]]:
    """List active Windows applications playing audio (filtering out noisy background system services)."""
    return _AUDIO_STA.call(_get_app_audio_sessions_sta)


def get_mixer_snapshot() -> dict[str, Any]:
    """Single atomic STA call returning master audio, sessions, and active endpoints."""
    def _do() -> dict[str, Any]:
        return {
            "master": _get_default_audio_state_sta(),
            "sessions": _get_app_audio_sessions_sta(),
            "endpoints": _list_audio_endpoints_sta(),
        }

    return _AUDIO_STA.call(_do)


def apply_temporary_volume(process_name: str | None, percent: int):
    """Snapshot and change the same COM targets on the STA. Return only scalar values and IDs."""
    target = max(0, min(100, int(percent))) / 100.0

    def apply():
        if process_name is None:
            endpoint = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(
                EDataFlow.eRender.value, ERole.eMultimedia.value)
            interface = endpoint.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = interface.QueryInterface(IAudioEndpointVolume)
            levels = {endpoint.GetId(): volume.GetMasterVolumeLevelScalar()}
            _AUDIO_STA.check_active()
            volume.SetMasterVolumeLevelScalar(target, None)
            return levels
        targets = []
        for session in AudioUtilities.GetAllSessions():
            proc = session.Process
            if proc and proc.name().lower() == process_name.lower():
                volume = session.SimpleAudioVolume
                targets.append((session.InstanceIdentifier, volume, volume.GetMasterVolume()))
        changed = {}
        try:
            for key, volume, level in targets:
                _AUDIO_STA.check_active()
                volume.SetMasterVolume(target, None)
                changed[key] = level
        except Exception:
            for key, volume, level in targets:
                if key in changed:
                    volume.SetMasterVolume(level, None)
            raise
        return changed

    return _AUDIO_STA.call(apply)


def restore_profile_volume(process_name: str | None, levels: dict):
    def restore():
        if process_name is None:
            endpoint = AudioUtilities.GetDeviceEnumerator().GetDevice(next(iter(levels)))
            interface = endpoint.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            _AUDIO_STA.check_active()
            interface.QueryInterface(IAudioEndpointVolume).SetMasterVolumeLevelScalar(next(iter(levels.values())), None)
        else:
            for session in AudioUtilities.GetAllSessions():
                key = session.InstanceIdentifier
                if key in levels:
                    _AUDIO_STA.check_active()
                    session.SimpleAudioVolume.SetMasterVolume(levels[key], None)
        return {"ok": True}
    return _AUDIO_STA.call(restore)


def set_app_audio_volume(process_name: str, percent: int) -> dict[str, Any]:
    """Set volume (0-100) for all audio sessions belonging to process_name."""
    clamped = max(0, min(100, int(percent)))
    target = process_name.lower()

    def _do():
        updated = matched = 0
        for s in AudioUtilities.GetAllSessions():
            if s.Process and s.Process.name().lower() == target:
                matched += 1
                try:
                    _AUDIO_STA.check_active()
                    s.SimpleAudioVolume.SetMasterVolume(clamped / 100.0, None)
                    updated += 1
                except Exception:
                    pass
        return {"ok": updated > 0, "unavailable": not matched, "process": process_name, "volume": clamped}

    return _AUDIO_STA.call(_do)


def set_app_audio_mute(process_name: str, muted: bool) -> dict[str, Any]:
    """Mute or unmute all audio sessions belonging to process_name."""
    target = process_name.lower()

    def _do():
        updated = 0
        for s in AudioUtilities.GetAllSessions():
            if s.Process and s.Process.name().lower() == target:
                try:
                    _AUDIO_STA.check_active()
                    s.SimpleAudioVolume.SetMute(1 if muted else 0, None)
                    updated += 1
                except Exception:
                    pass
        return {"ok": updated > 0, "process": process_name, "muted": bool(muted)}

    return _AUDIO_STA.call(_do)
