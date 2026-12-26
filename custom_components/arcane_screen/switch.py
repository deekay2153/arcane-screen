"""Dashboard visibility controls for Arcane Screen."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_STATUS
from .manager import ScreenManager


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([DashboardSwitch(hass.data[DOMAIN][entry.entry_id])])


class DashboardSwitch(SwitchEntity):
    """Show or dismiss the dashboard and track its current visible state."""

    _attr_has_entity_name = True
    _attr_translation_key = "dashboard"
    _attr_icon = "mdi:monitor-dashboard"
    _attr_should_poll = False

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._attr_unique_id = f"{mgr.entry.entry_id}_dashboard_switch"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_STATUS.format(self.mgr.entry.entry_id), self._update
            )
        )

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return self.mgr.dashboard_enabled and self.mgr.status not in ("hidden", "offline")

    async def async_turn_on(self, **kwargs) -> None:
        await self.mgr.async_enable_dashboard()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self.mgr.async_disable_dashboard()
        self.async_write_ha_state()
