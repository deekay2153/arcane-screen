"""Per-screen maintenance buttons for Arcane Screen."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .device import ScreenError
from .manager import ScreenManager


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    mgr = hass.data[DOMAIN][entry.entry_id]
    add([
        RestartPipupButton(mgr),
        ShowWelcomeButton(mgr),
        CloseWelcomeButton(mgr),
        WakeScreenButton(mgr),
        ApplyPipupPermissionsButton(mgr),
        ReinstallPipupButton(mgr),
    ])


class RestartPipupButton(ButtonEntity):
    """Restart PiPup on the Android screen."""

    _attr_has_entity_name = True
    _attr_translation_key = "restart_pipup"
    _attr_icon = "mdi:restart"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_restart_pipup"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        await self.mgr.async_restart_pipup()


class ShowWelcomeButton(ButtonEntity):
    """Show a simple welcome screen, using the configured screen name."""

    _attr_has_entity_name = True
    _attr_translation_key = "show_welcome"
    _attr_icon = "mdi:human-greeting"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_show_welcome"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        await self.mgr.async_welcome(self.mgr.entry.title, "", "", 0, [], 180, "")


class CloseWelcomeButton(ButtonEntity):
    """Dismiss the active welcome screen."""

    _attr_has_entity_name = True
    _attr_translation_key = "close_welcome"
    _attr_icon = "mdi:close-circle-outline"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_close_welcome"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        self.mgr.close_welcome()


class WakeScreenButton(ButtonEntity):
    """Wake the Android display using PiPup's power endpoint."""

    _attr_has_entity_name = True
    _attr_translation_key = "wake_screen"
    _attr_icon = "mdi:television-play"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_wake_screen"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        if not await self.mgr.screen.wake():
            raise HomeAssistantError("Couldn't wake the Android screen through PiPup")


class ApplyPipupPermissionsButton(ButtonEntity):
    """Reapply Android permissions without restarting PiPup."""

    _attr_has_entity_name = True
    _attr_translation_key = "apply_pipup_permissions"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:shield-check"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_apply_pipup_permissions"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        try:
            await self.mgr.screen.ensure_pipup_permissions()
        except ScreenError as err:
            raise HomeAssistantError(f"Couldn't apply PiPup permissions: {err}") from err


class ReinstallPipupButton(ButtonEntity):
    """Install the exact PiPup APK shipped with the current integration release."""

    _attr_has_entity_name = True
    _attr_translation_key = "reinstall_pipup"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:package-up"

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_reinstall_pipup"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_press(self) -> None:
        try:
            await self.mgr.screen.install_pipup(self.mgr.microphone_origin, force=True)
        except ScreenError as err:
            raise HomeAssistantError(f"Couldn't reinstall PiPup: {err}") from err
