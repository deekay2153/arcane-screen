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
    add([ApplyPipupPermissionsButton(mgr), ReinstallPipupButton(mgr)])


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
