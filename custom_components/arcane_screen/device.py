"""Talking to one screen: PiPup's HTTP API, ADB (install, permissions, optional nightly restart) and, on Hikvision indoor
stations, the ISAPI call that switches ADB on.

Hard-won rules from the screens this was built on:
- Shell commands are sent as ONE string through adb-shell, never through a local shell, so quoting can't split them
  into extra commands (a stray word once started a second copy of the intercom's own core process).
- PiPup can grow by several hundred MB a day on these 2 GB screens; above ~90% memory Hikvision's software restarts
  itself every few seconds. A nightly PiPup restart is enabled by default and can be disabled per screen.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import shlex
import tempfile
from typing import Any

import httpx

from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client

from .const import (
    PIPUP_APK_SHA256_URL,
    PIPUP_APK_URL,
    PIPUP_PACKAGE,
    PIPUP_PORT,
    PIPUP_VERSION,
    POPUP_ID,
)

_LOGGER = logging.getLogger(__name__)

MIN_SDK = 23            # PiPup 0.31 needs Android 6.0 or newer
SHELL_WAIT = 45.0       # seconds; some screens need extra time to transfer or install PiPup

RESTART_CMDS = (
    f"am force-stop {PIPUP_PACKAGE}",
    # QUICKBOOT_POWERON is not a protected broadcast; flag 0x20 includes stopped packages. Starts PiPup's service.
    f"am broadcast -f 0x20 -a android.intent.action.QUICKBOOT_POWERON -n {PIPUP_PACKAGE}/.Receiver",
)


class ScreenError(Exception):
    """Something on the screen didn't answer as expected (message is safe to show)."""


class Screen:
    """One Android screen running (or about to run) PiPup."""

    _refused: dict[str, bool] = {}   # host -> the station refused our login (cleared by a Home Assistant restart or by typing the login again in setup)

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        adb_port: int,
        hik_user: str | None = None,
        hik_password: str | None = None,
    ) -> None:
        self.hass = hass
        self.host = host
        self.adb_port = adb_port
        self.hik_user = hik_user
        self.hik_password = hik_password
        self._adb_lock = asyncio.Lock()

    # ---------------------------------------------------------------- PiPup HTTP
    @property
    def _base(self) -> str:
        return f"http://{self.host}:{PIPUP_PORT}"

    async def pipup_state(self) -> dict[str, Any] | None:
        try:
            r = await get_async_client(self.hass).get(f"{self._base}/state", timeout=5)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError):
            return None

    async def show(self, url: str, width: int, height: int, *, sound: str | None = None) -> bool:
        try:
            home = await get_async_client(self.hass).post(
                f"{self._base}/home", params={"url": url, "width": width, "height": height}, timeout=10
            )
            if home.status_code >= 300:
                _LOGGER.warning(
                    "PiPup on %s couldn't save the Arcane dashboard launcher target (HTTP %s)",
                    self.host,
                    home.status_code,
                )
                return False
        except httpx.HTTPError as err:
            _LOGGER.debug("save PiPup launcher target on %s failed: %s", self.host, err)
            return False
        body = {
            "id": POPUP_ID,
            "duration": 0,
            "fullscreen": True,
            "padding": 0,
            "borderWidth": 0,
            # dark, not white, while the page draws its first frame
            "backgroundColor": "#FF080C24",
            "media": {"web": {"uri": url, "width": width, "height": height}},
        }
        if sound:
            body["sound"] = sound
        try:
            r = await get_async_client(self.hass).post(f"{self._base}/notify", json=body, timeout=15)
            return r.status_code < 300
        except httpx.HTTPError as err:
            _LOGGER.debug("show on %s failed: %s", self.host, err)
            return False

    async def play_chime(self) -> bool:
        """Play PiPup's built-in chime without changing any popup."""
        try:
            response = await get_async_client(self.hass).post(
                f"{self._base}/sound", params={"sound": "default"}, timeout=5
            )
            return response.status_code < 300
        except httpx.HTTPError as err:
            _LOGGER.debug("sound-only playback on %s failed: %s", self.host, err)
            return False

    async def stop_chime(self) -> bool:
        """Stop a sound started through PiPup's sound-only endpoint."""
        try:
            response = await get_async_client(self.hass).post(
                f"{self._base}/sound", params={"action": "stop"}, timeout=5
            )
            return response.status_code < 300
        except httpx.HTTPError as err:
            _LOGGER.debug("stopping sound on %s failed: %s", self.host, err)
            return False

    async def wake(self) -> bool:
        """Turn the screen on through PiPup before showing an incoming call."""
        try:
            response = await get_async_client(self.hass).post(
                f"{self._base}/power", params={"state": "on"}, timeout=10
            )
            if response.status_code >= 300:
                return False
            data = response.json()
            return bool(data.get("ok", True) and data.get("reached", True)) if isinstance(data, dict) else True
        except (httpx.HTTPError, ValueError) as err:
            _LOGGER.debug("wake on %s failed: %s", self.host, err)
            return False

    async def play_sound(self, url: str, sender: str) -> bool:
        """Play a short voice clip using PiPup's notification sound player."""
        body = {
            "id": f"arcane_broadcast_{os.urandom(8).hex()}",
            "duration": 5,
            "title": "Voice broadcast",
            "message": f"From {sender}",
            "sound": url,
        }
        try:
            response = await get_async_client(self.hass).post(f"{self._base}/notify", json=body, timeout=15)
            return response.status_code < 300
        except httpx.HTTPError as err:
            _LOGGER.debug("voice broadcast to %s failed: %s", self.host, err)
            return False

    async def dismiss(self) -> bool:
        try:
            r = await get_async_client(self.hass).post(f"{self._base}/cancel", params={"id": POPUP_ID}, timeout=10)
            return r.status_code < 300
        except httpx.HTTPError:
            return False

    async def pipup_settings(self, **params: str) -> None:
        try:
            await get_async_client(self.hass).post(f"{self._base}/settings", params=params, timeout=10)
        except httpx.HTTPError as err:
            _LOGGER.debug("PiPup settings on %s failed: %s", self.host, err)

    # ---------------------------------------------------------------- Hikvision ISAPI
    async def hik_adb_on(self) -> bool:
        """Ask a Hikvision indoor station to switch ADB on: one attempt per call, and never again once it has refused
        the login (a station locks its admin account after a few wrong passwords)."""
        if not (self.hik_user and self.hik_password) or Screen._refused.get(self.host):
            return False
        url = f"http://{self.host}/ISAPI/VideoIntercom/RemoteControl/adb?format=json"
        try:
            async with httpx.AsyncClient(
                auth=httpx.DigestAuth(self.hik_user, self.hik_password), timeout=10, verify=False
            ) as client:
                r = await client.put(url, json={"Adb": {"command": "start"}})
        except httpx.HTTPError as err:
            _LOGGER.debug("ISAPI adb start on %s failed: %s", self.host, err)
            return False
        if r.status_code == 401:
            Screen._refused[self.host] = True
            raise ScreenError("The screen refused the Hikvision username or password")
        if r.status_code < 300:
            return True
        # Newer firmware (seen on a DS-KH9310, 2.2.88) accepts the login but no longer offers this switch: ADB is
        # turned on in the screen's own Developer options instead. The login worked, so carry on and use ADB.
        if "notsupport" in (r.text or "").lower():
            _LOGGER.debug("ISAPI adb switch not supported on %s, relying on ADB being on already", self.host)
            return True
        return False

    # ---------------------------------------------------------------- ADB
    async def _signer(self):
        from adb_shell.auth.keygen import keygen
        from adb_shell.auth.sign_pythonrsa import PythonRSASigner

        path = self.hass.config.path(".storage", "arcane_screen_adbkey")

        def load():
            if not os.path.isfile(path):
                keygen(path)
            with open(path, encoding="utf-8") as fh:
                priv = fh.read()
            with open(path + ".pub", encoding="utf-8") as fh:
                pub = fh.read()
            return PythonRSASigner(pub, priv)

        return await self.hass.async_add_executor_job(load)

    async def _connect(self):
        from adb_shell.adb_device_async import AdbDeviceTcpAsync

        signer = await self._signer()
        for attempt in (1, 2):
            dev = AdbDeviceTcpAsync(self.host, self.adb_port, default_transport_timeout_s=9.0)
            try:
                await dev.connect(rsa_keys=[signer], auth_timeout_s=20)
                return dev
            except Exception as err:  # noqa: BLE001 - adb-shell raises many kinds
                _LOGGER.debug("adb connect %s attempt %s: %s", self.host, attempt, err)
                try:
                    await dev.close()
                except Exception:  # noqa: BLE001
                    pass
                if attempt == 1 and await self.hik_adb_on():
                    await asyncio.sleep(3)
                    continue
                raise ScreenError(
                    "Couldn't reach ADB on the screen. On a Hikvision station check the admin login (on newer firmware, "
                    "turn ADB on in the screen's Developer options); on other screens turn on network ADB (and accept "
                    "the 'Allow USB debugging' prompt once)"
                ) from err
        raise ScreenError("Couldn't reach ADB on the screen")

    async def adb(self, *commands: str) -> list[str]:
        """Run shell commands, each passed as one string to the device. Returns their output."""
        async with self._adb_lock:
            dev = await self._connect()
            try:
                out = []
                for cmd in commands:
                    out.append(str(await dev.shell(cmd, transport_timeout_s=SHELL_WAIT, read_timeout_s=60) or "").strip())
                return out
            except Exception as err:  # noqa: BLE001 - adb-shell raises many kinds
                raise ScreenError(f"The screen stopped answering over ADB ({err})") from err
            finally:
                await dev.close()

    async def check_android(self) -> None:
        """Refuse early, with a clear message, on screens too old for PiPup (Android tells us only after the upload)."""
        sdk, release = await self.adb("getprop ro.build.version.sdk", "getprop ro.build.version.release")
        if sdk.isdigit() and int(sdk) < MIN_SDK:
            raise ScreenError(
                f"This screen runs Android {release or '?'} and PiPup needs Android 6.0 or newer, so it can't run here"
            )

    async def restart_pipup(self) -> None:
        await self.adb(*RESTART_CMDS)

    async def open_pipup_notification_settings(self) -> None:
        """Open PiPup's Android notification settings so its sound can be changed on the device."""
        await self.adb(
            "am start -S -a android.settings.APP_NOTIFICATION_SETTINGS "
            f"--es android.provider.extra.APP_PACKAGE {PIPUP_PACKAGE}"
        )

    async def open_pipup_app_settings(self) -> None:
        """Open PiPup's status and permission screen instead of the saved Arcane dashboard."""
        await self.adb(
            f"am start -n {PIPUP_PACKAGE}/.MainActivity "
            "-a nl.rogro82.pipup.action.OPEN_SETTINGS"
        )

    async def open_system_settings(self) -> None:
        """Open the Android Settings home screen on the device."""
        await self.adb("am start -a android.settings.SETTINGS")

    async def pipup_installed_version(self) -> str | None:
        (out,) = await self.adb(f"dumpsys package {PIPUP_PACKAGE} | grep versionName")
        out = out.strip()
        return out.split("=", 1)[1].strip() if "=" in out else None

    async def _install_pipup_apk(self, dev) -> str:
        """Install the pinned APK, allowing a safe version downgrade when switching releases."""
        install_command = "pm install -r /data/local/tmp/pipup.apk"
        res = str(await dev.shell(install_command, transport_timeout_s=SHELL_WAIT, read_timeout_s=180))
        if "INSTALL_FAILED_VERSION_DOWNGRADE" in res:
            # Keep app data when the same signer can install a lower pinned versionCode.
            res = str(await dev.shell(
                "pm install -r -d /data/local/tmp/pipup.apk", transport_timeout_s=SHELL_WAIT, read_timeout_s=180
            ))
        if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in res or "INSTALL_FAILED_VERSION_DOWNGRADE" in res:
            # Android may reject the signer or still refuse -d. Uninstall only as a last resort.
            removed = str(await dev.shell(
                f"pm uninstall {PIPUP_PACKAGE}", transport_timeout_s=SHELL_WAIT, read_timeout_s=60
            ))
            if "Success" not in removed:
                raise ScreenError(f"Couldn't replace the installed PiPup app ({removed.strip()[:160]})")
            res = str(await dev.shell(install_command, transport_timeout_s=SHELL_WAIT, read_timeout_s=180))
        return res

    async def pipup_diagnostics(self) -> dict[str, Any]:
        """Read the installed PiPup version and the Android permissions it needs."""
        package_dump, sdk_text, overlay_output, microphone_output = await self.adb(
            f"dumpsys package {PIPUP_PACKAGE}",
            "getprop ro.build.version.sdk",
            f"appops get {PIPUP_PACKAGE} SYSTEM_ALERT_WINDOW",
            f"appops get {PIPUP_PACKAGE} RECORD_AUDIO",
        )
        version_match = re.search(r"\bversionName=([^\s]+)", package_dump)

        def runtime_permission(name: str) -> bool | None:
            match = re.search(rf"{re.escape(name)}:\s*granted=(true|false)", package_dump, re.IGNORECASE)
            return match.group(1).lower() == "true" if match else None

        overlay_match = re.search(r"SYSTEM_ALERT_WINDOW:\s*(allow|ignore|deny|default|errored|foreground)", overlay_output, re.IGNORECASE)
        microphone_match = re.search(r"RECORD_AUDIO:\s*(allow|ignore|deny|default|errored|foreground)", microphone_output, re.IGNORECASE)
        overlay_mode = overlay_match.group(1).lower() if overlay_match else None
        microphone_mode = microphone_match.group(1).lower() if microphone_match else None
        sdk = int(sdk_text) if sdk_text.strip().isdigit() else None
        notification_permission: bool | str | None = (
            "not_required" if sdk is not None and sdk < 33 else runtime_permission("android.permission.POST_NOTIFICATIONS")
        )
        microphone_permission = runtime_permission("android.permission.RECORD_AUDIO")
        audio_routing_permission = runtime_permission("android.permission.MODIFY_AUDIO_SETTINGS")
        if audio_routing_permission is None:
            audio_routing_permission = False
        microphone_ok = microphone_permission is True and microphone_mode in {"allow", "foreground"}
        overlay_ok = overlay_mode in {"allow", "foreground"}
        version = version_match.group(1) if version_match else None
        checks = [version == PIPUP_VERSION if version else None, microphone_ok, overlay_ok, audio_routing_permission]
        if notification_permission != "not_required":
            checks.append(notification_permission)
        state = "unavailable" if version is None else "ok" if all(check is True for check in checks) else "attention"
        if version is not None and any(check is None for check in checks):
            state = "unknown"
        return {
            "state": state,
            "installed_version": version,
            "expected_version": PIPUP_VERSION,
            "version_matches": version == PIPUP_VERSION if version else None,
            "microphone_permission": microphone_permission,
            "microphone_appop": microphone_mode,
            "microphone_access": microphone_ok,
            "audio_routing_permission": audio_routing_permission,
            "overlay_appop": overlay_mode,
            "overlay_access": overlay_ok,
            "notification_permission": notification_permission,
        }

    async def pipup_memory_stats(self) -> dict[str, float | None]:
        """Read PiPup proportional memory and Android system RAM from ADB."""
        process_memory, system_memory = await self.adb(
            f"dumpsys meminfo {PIPUP_PACKAGE}",
            "cat /proc/meminfo",
        )
        pss_match = re.search(r"^\s*TOTAL\s+(\d+)\b", process_memory, re.MULTILINE)
        values = {
            key: int(value)
            for key, value in re.findall(r"^(MemTotal|MemAvailable|MemFree):\s*(\d+)\s+kB", system_memory, re.MULTILINE)
        }
        total_kb = values.get("MemTotal")
        available_kb = values.get("MemAvailable")
        if not pss_match or not total_kb:
            raise ScreenError("Android didn't return PiPup or system memory information")
        pss_kb = int(pss_match.group(1))
        return {
            "pipup_pss_mb": round(pss_kb / 1024, 1),
            "system_ram_total_mb": round(total_kb / 1024, 1),
            "system_ram_available_mb": round(available_kb / 1024, 1) if available_kb is not None else None,
            "system_ram_used_percent": (
                round((total_kb - available_kb) * 100 / total_kb, 1) if available_kb is not None else None
            ),
        }

    async def trim_pipup_memory(self) -> None:
        """Ask Android to trim PiPup's caches without restarting the process."""
        (result,) = await self.adb(f"am send-trim-memory {PIPUP_PACKAGE} RUNNING_LOW")
        if "no process" in result.lower() or "error" in result.lower():
            raise ScreenError(f"Android couldn't trim PiPup memory ({result[:160]})")

    async def configure_pipup_microphone(self, origin: str) -> None:
        """Allow microphone capture only from this configured HTTPS Home Assistant origin."""
        (result,) = await self.adb(
            f"am broadcast -f 0x20 -n {PIPUP_PACKAGE}/.ControlConfigReceiver "
            f"-a {PIPUP_PACKAGE}.SET_WEB_MICROPHONE_ORIGINS --es origins {shlex.quote(origin)}"
        )
        if "result=1" not in result:
            raise ScreenError(f"PiPup didn't accept the microphone origin over ADB ({result[:160]})")

    async def ensure_pipup_permissions(self) -> None:
        """Restore the permissions PiPup needs to draw its dashboard and capture voice."""
        (sdk_text,) = await self.adb("getprop ro.build.version.sdk")
        permission_commands = [
            f"pm grant {PIPUP_PACKAGE} android.permission.RECORD_AUDIO",
            f"cmd appops set {PIPUP_PACKAGE} RECORD_AUDIO allow",
        ]
        grant_indices = [0]
        if sdk_text.strip().isdigit() and int(sdk_text.strip()) >= 33:
            grant_indices.append(len(permission_commands))
            permission_commands.append(f"pm grant {PIPUP_PACKAGE} android.permission.POST_NOTIFICATIONS")
        results = await self.adb(
            *permission_commands,
            f"appops set {PIPUP_PACKAGE} SYSTEM_ALERT_WINDOW allow",
            f"appops get {PIPUP_PACKAGE} SYSTEM_ALERT_WINDOW",
        )
        grant_results = [results[index] for index in grant_indices]
        if any("not requested" in result.lower() or "exception" in result.lower() for result in grant_results):
            raise ScreenError("PiPup didn't accept one of the required Android permissions")
        if "system_alert_window: allow" not in results[-1].lower():
            raise ScreenError(f"Android didn't enable PiPup's overlay permission ({results[-1][:160]})")

    async def install_pipup(self, microphone_origin: str | None = None, *, force: bool = False) -> str:
        """Download the pinned official PiPup build when needed (or forced), verify, install and start it.

        Returns the installed version. PiPup's own update checks are switched off: updates come from this integration,
        one tested version at a time, so nobody has to tap Android's install prompt.
        """
        await self.check_android()
        current = await self.pipup_installed_version()
        if force or current != PIPUP_VERSION:
            r = await get_async_client(self.hass).get(PIPUP_APK_URL, follow_redirects=True, timeout=120)
            if r.status_code != 200:
                raise ScreenError(f"Couldn't download PiPup {PIPUP_VERSION} from GitHub (HTTP {r.status_code})")
            data = r.content
            checksum_response = await get_async_client(self.hass).get(
                PIPUP_APK_SHA256_URL, follow_redirects=True, timeout=30
            )
            if checksum_response.status_code != 200:
                raise ScreenError("Couldn't download the PiPup checksum; nothing was installed")
            expected_hash = checksum_response.text.strip().split(maxsplit=1)[0].lower()
            if not re.fullmatch(r"[0-9a-f]{64}", expected_hash) or hashlib.sha256(data).hexdigest() != expected_hash:
                raise ScreenError("The downloaded PiPup file didn't match its release checksum; nothing was installed")

            def save() -> str:
                fd, path = tempfile.mkstemp(suffix=".apk")
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                return path

            local = await self.hass.async_add_executor_job(save)
            try:
                async with self._adb_lock:
                    dev = await self._connect()
                    try:
                        await dev.push(local, "/data/local/tmp/pipup.apk", transport_timeout_s=SHELL_WAIT, read_timeout_s=120)
                        res = await self._install_pipup_apk(dev)
                        await dev.shell("rm /data/local/tmp/pipup.apk", transport_timeout_s=SHELL_WAIT)
                    except ScreenError:
                        raise
                    except Exception as err:  # noqa: BLE001
                        raise ScreenError(f"The screen stopped answering while PiPup was being installed ({err})") from err
                    finally:
                        await dev.close()
            finally:
                await self.hass.async_add_executor_job(os.remove, local)
            if "Success" not in res:
                raise ScreenError(f"Android didn't install PiPup: {res.strip()[:200]}")

        await self.ensure_pipup_permissions()
        await self.adb(*RESTART_CMDS)
        for _ in range(20):
            if await self.pipup_state() is not None:
                break
            await asyncio.sleep(1)
        else:
            raise ScreenError("PiPup was installed but didn't start; try a restart of the screen")
        await self.pipup_settings(updateChecks="false")
        if microphone_origin is not None:
            await self.configure_pipup_microphone(microphone_origin)
        return PIPUP_VERSION
