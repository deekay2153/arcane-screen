"""Screen status and diagnostic sensors for PiPup and Android resources."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    AUTO_MEMORY_TRIM_AVAILABLE_THRESHOLD_MB,
    AUTO_MEMORY_TRIM_COOLDOWN_MINUTES,
    AUTO_MEMORY_TRIM_INTERVAL_MINUTES,
    AUTO_MEMORY_TRIM_PSS_THRESHOLD_MB,
    DEFAULT_AUTO_MEMORY_TRIM,
    DOMAIN,
    OPT_AUTO_MEMORY_TRIM,
    PIPUP_VERSION,
    SIGNAL_STATUS,
    VERSION,
)
from .device import ScreenError
from .manager import ScreenManager

STATES = ["starting", "showing", "hidden", "in_call", "reconnecting", "offline"]
DIAGNOSTIC_STATES = ["ok", "attention", "unknown", "unavailable"]
SCAN_INTERVAL = timedelta(minutes=5)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    mgr = hass.data[DOMAIN][entry.entry_id]
    add([StatusSensor(mgr), PipupDiagnosticsSensor(mgr), PipupMemorySensor(mgr)])


class StatusSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATES
    _attr_should_poll = False

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        eid = mgr.entry.entry_id
        self._attr_unique_id = f"{eid}_status"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, eid)},
            name=mgr.entry.title,
            configuration_url=mgr.page_url(),
            manufacturer="Arcane Screen",
            model="Screen dashboard (PiPup)",
            sw_version=f"{VERSION} / PiPup {PIPUP_VERSION}",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_STATUS.format(self.mgr.entry.entry_id), self._update)
        )

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> str:
        return self.mgr.status

    @property
    def extra_state_attributes(self) -> dict:
        m = self.mgr
        return {
            "listeners": len(m.line.queues),
            "in_call": m.in_call,
            "hidden_until": m.hidden_until.isoformat() if m.hidden_until else None,
            "last_pipup_restart": m.last_restart.isoformat() if m.last_restart else None,
            "last_error": m.last_error,
            "notices": list(m.notices),   # ids of the notices on the screen now (blueprints check this)
        }


class PipupDiagnosticsSensor(SensorEntity):
    """PiPup installation and permission checks, refreshed over ADB every five minutes."""

    _attr_has_entity_name = True
    _attr_translation_key = "pipup_diagnostics"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = DIAGNOSTIC_STATES

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._diagnostics: dict = {"state": "unknown"}
        self._last_checked: str | None = None
        self._attr_unique_id = f"{mgr.entry.entry_id}_pipup_diagnostics"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self.async_update()
        self.async_write_ha_state()

    async def async_update(self) -> None:
        try:
            self._diagnostics = await self.mgr.screen.pipup_diagnostics()
        except ScreenError:
            self._diagnostics = {"state": "unavailable"}
        self._last_checked = dt_util.utcnow().isoformat()

    @property
    def native_value(self) -> str:
        return self._diagnostics.get("state", "unknown")

    @property
    def extra_state_attributes(self) -> dict:
        return {
            **{key: value for key, value in self._diagnostics.items() if key != "state"},
            "last_checked": self._last_checked,
        }


class PipupMemorySensor(SensorEntity):
    """PiPup PSS and available device RAM, refreshed over ADB every five minutes."""

    _attr_has_entity_name = True
    _attr_translation_key = "pipup_memory"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = "MB"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, mgr: ScreenManager) -> None:
        self.mgr = mgr
        self._stats: dict[str, float | None] = {}
        self._last_checked: str | None = None
        self._attr_unique_id = f"{mgr.entry.entry_id}_pipup_memory"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mgr.entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self.async_update()
        self.async_write_ha_state()

    async def async_update(self) -> None:
        try:
            self._stats = await self.mgr.screen.pipup_memory_stats()
        except ScreenError:
            self._stats = {}
        self._last_checked = dt_util.utcnow().isoformat()

    @property
    def available(self) -> bool:
        return "pipup_pss_mb" in self._stats

    @property
    def native_value(self) -> float | None:
        return self._stats.get("pipup_pss_mb")

    @property
    def extra_state_attributes(self) -> dict:
        return {
            **{key: value for key, value in self._stats.items() if key != "pipup_pss_mb"},
            "automatic_trim_enabled": self.mgr.opts.get(OPT_AUTO_MEMORY_TRIM, DEFAULT_AUTO_MEMORY_TRIM),
            "automatic_trim_last_run": (
                self.mgr.last_memory_trim.isoformat() if self.mgr.last_memory_trim else None
            ),
            "automatic_trim_interval_minutes": AUTO_MEMORY_TRIM_INTERVAL_MINUTES,
            "automatic_trim_cooldown_minutes": AUTO_MEMORY_TRIM_COOLDOWN_MINUTES,
            "automatic_trim_pss_threshold_mb": AUTO_MEMORY_TRIM_PSS_THRESHOLD_MB,
            "automatic_trim_available_ram_threshold_mb": AUTO_MEMORY_TRIM_AVAILABLE_THRESHOLD_MB,
            "last_checked": self._last_checked,
        }
