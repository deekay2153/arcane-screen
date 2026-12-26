"""One screen: what to show, when to show it, and what the page is allowed to do."""
from __future__ import annotations

import asyncio
import hashlib
import importlib
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import (
    ACT_URL,
    CALL_IDLE_STATES,
    CONF_ADB_PORT,
    CONF_HA_URL,
    CONF_HIK_PASSWORD,
    CONF_HIK_USER,
    CONF_HOST,
    CONF_KEY,
    COVER_DOMAIN,
    DOMAIN,
    EVENT_NOTICE_CLEARED,
    EVENT_WELCOME_CLOSED,
    WELCOME_MAX_CAMERAS,
    DEFAULT_HEIGHT,
    ENERGY_REFRESH_MINUTES,
    AUTO_MEMORY_TRIM_AVAILABLE_THRESHOLD_MB,
    AUTO_MEMORY_TRIM_COOLDOWN_MINUTES,
    AUTO_MEMORY_TRIM_INTERVAL_MINUTES,
    AUTO_MEMORY_TRIM_PSS_THRESHOLD_MB,
    DEFAULT_AUTO_MEMORY_TRIM,
    DEFAULT_RESTART_TIME,
    DEFAULT_RESTART_ENABLED,
    DEFAULT_RETURN_MIN,
    DEFAULT_WIDTH,
    FEED_URL,
    MAX_BUTTONS,
    MAX_CHIPS,
    MAX_PAGE_BUTTONS,
    MAX_PAGE_TILES,
    MAX_PAGES,
    OPT_BUTTONS,
    OPT_BUTTON_NAMES,
    OPT_BUTTON_ICONS,
    OPT_BROADCAST_URL,
    OPT_SCRIPT_INSTANCES,
    OPT_SCRIPT_DATA_INSTANCES,
    OPT_ITEM_ORDER,
    OPT_SCREEN_MODE,
    OPT_DASHBOARD_PATH,
    OPT_PAGES,
    OPT_PAGE_VISIBLE,
    OPT_PAGE_TILE_NAMES,
    OPT_PAGE_TILE_ICONS,
    PAGE_ICONS,
    OPT_BUTTONS_WHEN,
    OPT_CALENDARS,
    OPT_CAMERAS,
    OPT_ENERGY_DASHBOARD,
    OPT_CALL,
    OPT_CHIPS,
    OPT_CHIP_NAMES,
    OPT_CHIP_ICONS,
    OPT_CLOCK_24,
    OPT_OPEN_ENTRANCES,
    ENTRANCE_CLASSES,
    OPT_HEIGHT,
    OPT_AUTO_MEMORY_TRIM,
    OPT_RESTART_TIME,
    OPT_RESTART_ENABLED,
    OPT_RETURN_MIN,
    OPT_WEATHER,
    OPT_WEATHER_HOURLY,
    OPT_WIDTH,
    POPUP_ID,
    PRESS_DOMAINS,
    SIGNAL_STATUS,
    STATIC_URL,
    TOGGLE_DOMAINS,
)
from .device import Screen, ScreenError

# Fingerprint of the page, read once when the module loads (Home Assistant imports it off the event loop).
# The page is served with long cache headers, so its address must change whenever its contents do,
# or a screen keeps showing the old copy after an update.
PAGE_STAMP = hashlib.sha256((Path(__file__).parent / "www" / "screen.html").read_bytes()).hexdigest()[:12]
from .feed import Line

_LOGGER = logging.getLogger(__name__)

PUSH_DELAY = 0.5
WATCHDOG = timedelta(seconds=30)
CALL_END_HOLD = 5
NO_LISTENER_GRACE = timedelta(seconds=25)
SHOW_MIN_GAP = timedelta(seconds=60)
BANNER_MAX = 120


def _num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class ScreenManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        d = entry.data
        self.key: str = d[CONF_KEY]
        self.screen = Screen(hass, d[CONF_HOST], d.get(CONF_ADB_PORT, 5555), d.get(CONF_HIK_USER), d.get(CONF_HIK_PASSWORD))
        self.line = Line()
        self.status = "starting"
        self.last_restart: datetime | None = None
        self.last_memory_trim: datetime | None = None
        self.last_error: str | None = None
        self.in_call = False
        # This is the persistent dashboard enable state controlled by the HA switch.
        # A normal dismiss (including an intercom call) remains temporary.
        self.dashboard_enabled = True
        self.hidden_until: datetime | None = None
        self._unsubs: list = []
        self._push_handle = None
        self._call_handle = None
        self._zero_since: datetime | None = dt_util.utcnow()
        # Notices stay on the screen until cleared, and are kept across restarts.
        self.notices: dict[str, dict[str, Any]] = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.notices.{entry.entry_id}")
        # Welcome home: a full-screen greeting with up to 3 cameras, shown on request and closed by time, tap or action.
        self.welcome: dict[str, Any] | None = None
        self._welcome_handle = None
        self._last_show: datetime | None = None
        self._forecast: dict[str, list] = {"hourly": [], "daily": []}
        self._events: list[dict] = []
        self._events_more = 0
        self._energy_items: list[dict[str, Any]] = []
        self._energy_data: dict[str, Any] = {"items": [], "updated": None}
        self._energy_watched: set[str] = set()
        self._energy_manager_listener_registered = False

    @property
    def broadcast_url(self) -> str:
        if OPT_BROADCAST_URL in self.opts:
            value = str(self.opts.get(OPT_BROADCAST_URL) or "").strip().rstrip("/")
            if not value:
                return ""
            parsed = urlsplit(value)
            return value if parsed.scheme == "https" and parsed.netloc else ""
        # Existing HTTPS configs keep broadcast enabled after upgrading.
        parsed = urlsplit(self.entry.data.get(CONF_HA_URL, ""))
        return f"https://{parsed.netloc}" if parsed.scheme == "https" and parsed.netloc else ""

    @property
    def microphone_origin(self) -> str:
        parsed = urlsplit(self.broadcast_url)
        return f"https://{parsed.netloc}" if parsed.scheme == "https" and parsed.netloc else ""

    # ------------------------------------------------------------------ options
    @property
    def opts(self) -> dict[str, Any]:
        return self.entry.options

    @property
    def chips(self) -> list[str]:
        return list(self.opts.get(OPT_CHIPS, []))[:MAX_CHIPS]

    @property
    def buttons(self) -> list[str]:
        return list(self.opts.get(OPT_BUTTONS, []))[:MAX_BUTTONS]

    def _script_instances(self) -> list[dict[str, Any]]:
        return [
            item for item in (self.opts.get(OPT_SCRIPT_INSTANCES) or [])
            if isinstance(item, dict) and isinstance(item.get("entity_id"), str) and item["entity_id"].startswith("script.")
        ]

    def _items(
        self,
        entities: list[str],
        scope: str,
        *,
        page_id: str = "",
        names: list[str] | None = None,
        icons: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        prefix = f"page:{page_id}" if page_id else "main"
        occurrences: dict[str, int] = {}
        items = []
        for index, entity_id in enumerate(entities):
            occurrences[entity_id] = occurrences.get(entity_id, 0) + 1
            items.append({
                "entity_id": entity_id,
                "key": f"{prefix}:{scope}:{index}",
                "order_token": f"entity:{entity_id}:{occurrences[entity_id]}",
                "name_override": names[index] if names and index < len(names) else "",
                "icon_override": icons[index] if icons and index < len(icons) else "",
            })
        for instance in self._script_instances():
            if instance.get("scope") != scope or (page_id and instance.get("page_id") != page_id) or (not page_id and instance.get("page_id")):
                continue
            items.append({
                "entity_id": instance["entity_id"],
                "key": f"instance:{instance.get('id', '')}",
                "order_token": f"instance:{instance.get('id', '')}",
                "name_override": str(instance.get("name") or ""),
                "icon_override": str(instance.get("icon") or ""),
            })
        order_key = f"{scope}:{page_id}" if page_id else scope
        section_orders = self.opts.get(OPT_ITEM_ORDER) or {}
        order = section_orders.get(order_key, []) if isinstance(section_orders, dict) else []
        if isinstance(order, list):
            rank = {token: index for index, token in enumerate(order) if isinstance(token, str)}
            fallback = len(rank)
            items.sort(key=lambda item: rank.get(item["order_token"], fallback))
        return items

    def _script_variables(self, item: dict[str, Any]) -> dict[str, Any]:
        per_instance = self.opts.get(OPT_SCRIPT_DATA_INSTANCES) or {}
        if isinstance(per_instance, dict) and item.get("key") in per_instance:
            value = per_instance[item["key"]]
            return value if isinstance(value, dict) else {}
        legacy = self.opts.get("script_data") or {}
        value = legacy.get(item["entity_id"], {}) if isinstance(legacy, dict) else {}
        return value if isinstance(value, dict) else {}

    @property
    def button_items(self) -> list[dict[str, Any]]:
        names = self.opts.get(OPT_BUTTON_NAMES) or []
        icons = self.opts.get(OPT_BUTTON_ICONS) or []
        return self._items(self.buttons, "main_button", names=names, icons=icons)[:MAX_BUTTONS]

    @property
    def chip_items(self) -> list[dict[str, Any]]:
        return self._items(
            self.chips, "main_chip", names=self.opts.get(OPT_CHIP_NAMES) or [], icons=self.opts.get(OPT_CHIP_ICONS) or []
        )[:MAX_CHIPS]

    @property
    def cameras(self) -> list[str]:
        return [str(e) for e in (self.opts.get(OPT_CAMERAS, []) or []) if isinstance(e, str) and e.startswith("camera.")]

    @property
    def pages(self) -> list[dict[str, Any]]:
        """The row of page buttons above the chips; each page has its own buttons and tiles."""
        out: list[dict[str, Any]] = []
        for source_i, p in enumerate(list(self.opts.get(OPT_PAGES, []) or [])[:MAX_PAGES]):
            if not isinstance(p, dict):
                continue
            if not p.get(OPT_PAGE_VISIBLE, True):
                continue
            icon = str(p.get("icon") or "grid")
            page_id = str(p.get("id") or f"legacy-page-{source_i}")
            out.append({
                "key": source_i,
                "id": page_id,
                "name": str(p.get("name") or "Page"),
                "icon": icon if icon in PAGE_ICONS else "grid",
                "buttons": self._items(
                    [str(e) for e in (p.get("buttons") or [])], "page_button", page_id=page_id,
                    names=[str(v) if v is not None else "" for v in (p.get("button_names") or [])],
                    icons=[str(v) if v is not None else "" for v in (p.get("button_icons") or [])],
                ),
                "tiles": self._items(
                    [str(e) for e in (p.get("tiles") or [])], "page_tile", page_id=page_id,
                    names=[str(v) if v is not None else "" for v in (p.get(OPT_PAGE_TILE_NAMES) or [])],
                    icons=[str(v) if v is not None else "" for v in (p.get(OPT_PAGE_TILE_ICONS) or [])],
                ),
                "tile_columns": 4 if p.get("tile_columns") == 4 else 2,
                "button_rows": p.get("button_rows") or [],
                "button_row_headers": p.get("button_row_headers") or [],
                "tile_rows": p.get("tile_rows") or [],
                "tile_row_headers": p.get("tile_row_headers") or [],
                "header": str(p.get("header") or ""),
                "tile_header": str(p.get("tile_header") or ""),
            })
        return out

    def page_url(self) -> str:
        if self.opts.get(OPT_SCREEN_MODE, "arcane") == "home_assistant":
            path = str(self.opts.get(OPT_DASHBOARD_PATH, "/lovelace/0") or "/lovelace/0").strip()
            try:
                parsed_path = urlsplit(path)
            except ValueError:
                parsed_path = urlsplit("")
                path = ""
            # Keep the destination on this configured Home Assistant instance.
            if (
                not path.startswith("/")
                or path.startswith("//")
                or parsed_path.scheme
                or parsed_path.netloc
                or parsed_path.query
                or parsed_path.fragment
            ):
                path = "/lovelace/0"
            base = (self.broadcast_url or self.entry.data[CONF_HA_URL]).rstrip("/")
            return f"{base}{path}"
        # If voice/calls use a secure origin, load the dashboard from that same origin too.
        # WebView only exposes getUserMedia on the page's actual HTTPS origin; a separate
        # HTTPS microphone allow-list cannot make a dashboard loaded over HTTP secure.
        base = (self.broadcast_url or self.entry.data[CONF_HA_URL]).rstrip("/")
        eid = self.entry.entry_id
        feed = FEED_URL.format(key=self.key, screen=eid)
        act = ACT_URL.format(key=self.key, screen=eid)
        return (
            f"{base}{STATIC_URL}/screen.html?v={PAGE_STAMP}&id={POPUP_ID}"
            f"#feed={quote(feed, safe='')}&act={quote(act, safe='')}"
        )

    # ------------------------------------------------------------------ life cycle
    async def async_start(self) -> None:
        try:
            await self.screen.configure_pipup_microphone(self.microphone_origin)
        except ScreenError as err:
            _LOGGER.warning("%s: couldn't configure PiPup microphone access over ADB: %s", self.entry.title, err)
        saved = await self._store.async_load()
        if isinstance(saved, dict):
            self.notices = {k: v for k, v in saved.items() if isinstance(v, dict)}
        if self.opts.get(OPT_ENERGY_DASHBOARD, False):
            await self._refresh_energy()
        watched = {item["entity_id"] for item in self.chip_items + self.button_items} | {"sun.sun"}
        for p in self.pages:
            watched |= {item["entity_id"] for item in p["buttons"] + p["tiles"]}
        for k in (OPT_WEATHER, OPT_BUTTONS_WHEN, OPT_CALL):
            if self.opts.get(k):
                watched.add(self.opts[k])
        watched |= set(self.opts.get(OPT_CALENDARS, []))
        watched |= self._energy_watched
        self._unsubs.append(async_track_state_change_event(self.hass, list(watched), self._on_state))
        self._unsubs.append(async_track_time_interval(self.hass, self._watchdog, WATCHDOG))
        self._unsubs.append(async_track_time_interval(self.hass, self._refresh_forecast, timedelta(minutes=30)))
        self._unsubs.append(async_track_time_interval(self.hass, self._refresh_events, timedelta(minutes=15)))
        if self.opts.get(OPT_ENERGY_DASHBOARD, False):
            self._unsubs.append(async_track_time_interval(
                self.hass, self._refresh_energy, timedelta(minutes=ENERGY_REFRESH_MINUTES)
            ))
        if self.opts.get(OPT_AUTO_MEMORY_TRIM, DEFAULT_AUTO_MEMORY_TRIM):
            self._unsubs.append(async_track_time_interval(
                self.hass, self._trim_memory_if_needed, timedelta(minutes=AUTO_MEMORY_TRIM_INTERVAL_MINUTES)
            ))
        if self.opts.get(OPT_RESTART_ENABLED, DEFAULT_RESTART_ENABLED):
            hh, mm, ss = (int(x) for x in str(self.opts.get(OPT_RESTART_TIME, DEFAULT_RESTART_TIME)).split(":"))
            self._unsubs.append(async_track_time_change(self.hass, self._nightly, hour=hh, minute=mm, second=ss))
        call = self.opts.get(OPT_CALL)
        if call and (st := self.hass.states.get(call)):
            self.in_call = self._is_call(st)
        await self._refresh_forecast()
        await self._refresh_events()
        self.push()
        if self._wanted():
            # same popup id + same address: PiPup only reschedules a page that is already up, it doesn't rebuild it
            self.hass.async_create_task(self.async_show(force=True))

    async def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()
        for h in (self._push_handle, self._call_handle, self._welcome_handle):
            if h:
                h()
        self.line.send(None)

    def _set_status(self, status: str) -> None:
        if status != self.status:
            self.status = status
        async_dispatcher_send(self.hass, SIGNAL_STATUS.format(self.entry.entry_id))

    @callback
    def listeners_changed(self) -> None:
        n = len(self.line.queues)
        self._zero_since = None if n else dt_util.utcnow()
        if n:
            self._set_status("showing")
        elif not self.in_call and not self._hidden():
            self._set_status("reconnecting")
        else:
            async_dispatcher_send(self.hass, SIGNAL_STATUS.format(self.entry.entry_id))

    # ------------------------------------------------------------------ showing / hiding
    def _hidden(self) -> bool:
        return self.hidden_until is not None and dt_util.utcnow() < self.hidden_until

    def _wanted(self) -> bool:
        return self.dashboard_enabled and not self.in_call and not self._hidden()

    async def async_enable_dashboard(self) -> None:
        self.dashboard_enabled = True
        self.hidden_until = None
        if not self.in_call:
            await self.async_show(force=True)
        else:
            async_dispatcher_send(self.hass, SIGNAL_STATUS.format(self.entry.entry_id))

    async def async_disable_dashboard(self) -> None:
        self.dashboard_enabled = False
        self.hidden_until = None
        await self.screen.dismiss()
        self._set_status("hidden")

    async def async_show(self, force: bool = False) -> bool:
        now = dt_util.utcnow()
        if not force and self._last_show and now - self._last_show < SHOW_MIN_GAP:
            return False
        self._last_show = now
        ok = await self.screen.show(
            self.page_url(), int(self.opts.get(OPT_WIDTH, DEFAULT_WIDTH)), int(self.opts.get(OPT_HEIGHT, DEFAULT_HEIGHT))
        )
        if not ok:
            self.last_error = "PiPup didn't answer"
            self._set_status("offline")
        return ok

    async def async_dismiss(self, minutes: float | None = None) -> None:
        if minutes:
            self.hidden_until = dt_util.utcnow() + timedelta(minutes=minutes)
        await self.screen.dismiss()
        self._set_status("in_call" if self.in_call else "hidden")

    async def _watchdog(self, _now=None) -> None:
        if self.in_call or not self.dashboard_enabled:
            return
        if self.hidden_until and not self._hidden():
            self.hidden_until = None
            await self.async_show(force=True)
            return
        if self._hidden():
            return
        if not self.line.queues and self._zero_since and dt_util.utcnow() - self._zero_since > NO_LISTENER_GRACE:
            await self.async_show()

    # ------------------------------------------------------------------ calls
    def _is_call(self, st: State | None) -> bool:
        return st is not None and str(st.state).lower() not in CALL_IDLE_STATES

    @callback
    def _call_changed(self, st: State | None) -> None:
        busy = self._is_call(st)
        if self._call_handle:
            self._call_handle()
            self._call_handle = None
        if busy and not self.in_call:
            self.in_call = True
            self.hass.async_create_task(self.async_dismiss())
        elif not busy and self.in_call:
            # back a few seconds after the call screen has gone, so it never flickers over a call that resumes
            @callback
            def done(_now):
                self._call_handle = None
                self.in_call = False
                if not self._hidden():
                    self.hass.async_create_task(self.async_show(force=True))

            self._call_handle = async_call_later(self.hass, CALL_END_HOLD, done)

    # ------------------------------------------------------------------ nightly PiPup restart
    async def _nightly(self, _now=None) -> None:
        if self.in_call:
            _LOGGER.info("%s: nightly PiPup restart skipped (call in progress)", self.entry.title)
            return
        await self.async_restart_pipup()

    async def _trim_memory_if_needed(self, _now=None) -> None:
        """Ask Android to trim PiPup when it is using a lot of memory or RAM is low."""
        if self.in_call:
            return
        now = dt_util.utcnow()
        if self.last_memory_trim and now - self.last_memory_trim < timedelta(minutes=AUTO_MEMORY_TRIM_COOLDOWN_MINUTES):
            return
        try:
            stats = await self.screen.pipup_memory_stats()
        except ScreenError as err:
            _LOGGER.debug("%s: couldn't check PiPup memory before automatic trim: %s", self.entry.title, err)
            return
        pss_mb = stats.get("pipup_pss_mb")
        available_mb = stats.get("system_ram_available_mb")
        pss_high = pss_mb is not None and pss_mb >= AUTO_MEMORY_TRIM_PSS_THRESHOLD_MB
        ram_low = available_mb is not None and available_mb <= AUTO_MEMORY_TRIM_AVAILABLE_THRESHOLD_MB
        if not (pss_high or ram_low):
            return
        try:
            await self.screen.trim_pipup_memory()
        except ScreenError as err:
            _LOGGER.warning("%s: automatic PiPup memory trim failed: %s", self.entry.title, err)
            return
        self.last_memory_trim = now
        _LOGGER.info(
            "%s: asked Android to trim PiPup memory (PSS %.1f MB, available RAM %s MB)",
            self.entry.title,
            pss_mb or 0,
            f"{available_mb:.1f}" if available_mb is not None else "unknown",
        )

    async def async_restart_pipup(self) -> None:
        try:
            await self.screen.restart_pipup()
        except ScreenError as err:
            self.last_error = str(err)
            _LOGGER.warning("%s: PiPup restart failed: %s", self.entry.title, err)
            self._set_status("offline")
            return
        self.last_restart = dt_util.utcnow()
        for _ in range(20):
            await asyncio.sleep(1)
            if await self.screen.pipup_state() is not None:
                break
        if self._wanted():
            await self.async_show(force=True)

    # ------------------------------------------------------------------ data
    @callback
    def _on_state(self, event: Event) -> None:
        eid = event.data["entity_id"]
        new = event.data.get("new_state")
        if eid == self.opts.get(OPT_CALL):
            self._call_changed(new)
            return
        if eid == self.opts.get(OPT_WEATHER):
            self.hass.async_create_task(self._refresh_forecast())
        if eid in self.opts.get(OPT_CALENDARS, []):
            self.hass.async_create_task(self._refresh_events())
        self.push()

    @callback
    def push(self) -> None:
        if self._push_handle:
            return

        @callback
        def go(_now):
            self._push_handle = None
            self.line.publish(self.build())

        self._push_handle = async_call_later(self.hass, PUSH_DELAY, go)

    async def _refresh_forecast(self, _now=None) -> None:
        w = self.opts.get(OPT_WEATHER)
        if not w or not self.hass.services.has_service("weather", "get_forecasts"):
            return
        for kind in ("hourly", "daily"):
            src = (self.opts.get(OPT_WEATHER_HOURLY) or w) if kind == "hourly" else w
            try:
                res = await self.hass.services.async_call(
                    "weather", "get_forecasts", {"entity_id": src, "type": kind}, blocking=True, return_response=True
                )
                self._forecast[kind] = (res or {}).get(src, {}).get("forecast", []) or []
            except Exception as err:  # noqa: BLE001 - some weather entities don't support every type
                _LOGGER.debug("forecast %s for %s: %s", kind, src, err)
                self._forecast[kind] = []
        self.push()

    async def _refresh_events(self, _now=None) -> None:
        cals = self.opts.get(OPT_CALENDARS, [])
        if not cals:
            return
        start = dt_util.now()
        end = start + timedelta(days=7)
        out: list[dict] = []
        try:
            res = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {"entity_id": cals, "start_date_time": start.isoformat(), "end_date_time": end.isoformat()},
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("calendar events: %s", err)
            return
        for cal in (res or {}).values():
            for e in cal.get("events", []):
                out.append({"start": str(e.get("start")), "title": e.get("summary") or ""})
        out.sort(key=lambda e: e["start"])
        self._events, self._events_more = out[:12], max(0, len(out) - 12)
        self.push()

    async def _refresh_energy(self, _now=None) -> None:
        """Load Energy dashboard sources and today's hourly recorder statistics."""
        if not self.opts.get(OPT_ENERGY_DASHBOARD, False):
            return
        try:
            energy_data_module = await self.hass.async_add_executor_job(
                importlib.import_module, "homeassistant.components.energy.data"
            )
            energy_manager = await energy_data_module.async_get_manager(self.hass)
            prefs = energy_manager.data or {}
            if not self._energy_manager_listener_registered:
                listen_updates = getattr(energy_manager, "async_listen_updates", None)
                if callable(listen_updates):
                    listen_updates(self._refresh_energy)
                    self._energy_manager_listener_registered = True
        except Exception as err:  # noqa: BLE001 - energy support is optional and must not stop screen setup
            _LOGGER.debug("%s: couldn't load Home Assistant Energy preferences: %s", self.entry.title, err)
            self._energy_items = []
            self._energy_data = {"items": [], "updated": dt_util.now().isoformat(), "error": "Energy data unavailable"}
            self.push()
            return

        items: list[dict[str, Any]] = []
        watched: set[str] = set()

        def add_item(
            name: str,
            resource: str,
            statistic_id: Any,
            rate_id: Any = None,
            kind: str = "other",
            battery_meta: dict[str, Any] | None = None,
        ) -> None:
            if not isinstance(statistic_id, str) or not statistic_id:
                return
            rate = rate_id if isinstance(rate_id, str) and "." in rate_id else None
            state = self.hass.states.get(statistic_id)
            default_unit = {"electricity": "kWh", "gas": "m³", "water": "L", "heat": "kWh"}.get(resource, "")
            unit = default_unit or (state.attributes.get("unit_of_measurement") if state else None)
            item = {
                "id": statistic_id,
                "name": name,
                "resource": resource,
                "kind": kind,
                "unit": str(unit),
                "rate_id": rate,
                "rate_unit": "",
                "hourly": [0.0] * 24,
                "today": None,
            }
            if battery_meta:
                item.update(battery_meta)
            items.append(item)
            if rate:
                watched.add(rate)

        sources = prefs.get("sources") if isinstance(prefs, dict) else None
        if (not isinstance(sources, list) or not sources) and isinstance(prefs, dict):
            sources = prefs.get("energy_sources")
        devices = prefs.get("devices") if isinstance(prefs, dict) else None
        if (not isinstance(devices, list) or not devices) and isinstance(prefs, dict):
            devices = []
            for key, resource in (
                ("device_consumption", "electricity"),
                ("device_consumption_gas", "gas"),
                ("device_consumption_water", "water"),
                ("device_consumption_heat", "heat"),
            ):
                devices.extend(
                    {"resource": resource, **device}
                    for device in prefs.get(key, [])
                    if isinstance(device, dict)
                )
        if isinstance(sources, list):
            for source in sources:
                if not isinstance(source, dict):
                    continue
                resource = source.get("resource")
                source_type = source.get("type")
                legacy = {
                    "grid": ("electricity", "meter"),
                    "solar": ("electricity", "production"),
                    "battery": ("electricity", "storage"),
                    "home": ("electricity", "home"),
                    "gas": ("gas", "meter"),
                    "water": ("water", "meter"),
                    "heat": ("heat", "meter"),
                }
                if resource is None and isinstance(source_type, str) and source_type in legacy:
                    resource, source_type = legacy[source_type]
                resource = str(resource or "electricity")
                name = str(source.get("name") or resource.title())
                rate = source.get("stat_rate")
                if source.get("flow_from") or source.get("flow_to"):
                    power = source.get("power") or []
                    rate = (power[0].get("stat_rate") if power and isinstance(power[0], dict) else rate)
                    for flow in source.get("flow_from", []):
                        if isinstance(flow, dict):
                            add_item(name + " import", resource, flow.get("stat_energy_from"), rate, "grid_import")
                    for flow in source.get("flow_to", []):
                        if isinstance(flow, dict):
                            add_item(name + " export", resource, flow.get("stat_energy_to"), kind="grid_export")
                    continue
                if source_type == "meter" and resource == "electricity":
                    add_item(name + " import", resource, source.get("stat_energy_from"), rate, "grid_import")
                    add_item(name + " export", resource, source.get("stat_energy_to"), kind="grid_export")
                elif source_type == "production":
                    add_item(name, resource, source.get("stat_energy_from"), rate, "solar")
                elif source_type == "home":
                    add_item(name, resource, source.get("stat_energy_to") or source.get("stat_energy_from"), rate, "home")
                elif source_type == "storage":
                    battery_name = source.get("name")
                    candidate_ids = [source.get("stat_soc"), rate]
                    candidate_ids.extend(source.get(key) for key in (
                        "stat_energy_from_grid", "stat_energy_from_solar", "stat_energy_to_home",
                        "stat_energy_to_grid", "stat_energy_from", "stat_energy_to",
                    ))
                    if not battery_name or str(battery_name).strip().lower() in ("battery", "electricity"):
                        for candidate in candidate_ids:
                            state = self.hass.states.get(candidate) if isinstance(candidate, str) else None
                            if state and state.attributes.get("friendly_name"):
                                battery_name = str(state.attributes["friendly_name"])
                                break
                    if not battery_name:
                        anchor = next((candidate for candidate in candidate_ids if isinstance(candidate, str)), "")
                        battery_name = anchor.rsplit(".", 1)[-1].replace("_", " ").title() if anchor else "Battery"
                    battery_name = str(battery_name or "Battery")
                    battery_meta = {
                        "soc_id": source.get("stat_soc"),
                        "capacity": source.get("capacity"),
                        "capacity_id": source.get("entity_capacity"),
                    }
                    directions = (
                        ("stat_energy_from_grid", "from grid", "battery_from_grid"),
                        ("stat_energy_from_solar", "from solar", "battery_from_solar"),
                        ("stat_energy_to_home", "to home", "battery_to_home"),
                        ("stat_energy_to_grid", "to grid", "battery_to_grid"),
                    )
                    if any(source.get(key) for key, _, _ in directions):
                        for key, label, kind in directions:
                            add_item(battery_name + " " + label, resource, source.get(key), rate, kind, battery_meta)
                    else:
                        add_item(battery_name + " discharged", resource, source.get("stat_energy_from"), rate, "battery_discharge", battery_meta)
                        add_item(battery_name + " charged", resource, source.get("stat_energy_to"), kind="battery_charge", battery_meta=battery_meta)
                else:
                    kind = {"gas": "gas", "water": "water", "heat": "heat"}.get(resource, "other")
                    add_item(name, resource, source.get("stat_energy_from"), rate, kind)
        if isinstance(devices, list):
            for device in devices:
                if isinstance(device, dict):
                    add_item(str(device.get("name") or "Device"), str(device.get("resource") or "electricity"),
                             device.get("stat_consumption"), device.get("stat_rate"), "device")

        if not items:
            source_count = len(sources) if isinstance(sources, list) else 0
            device_count = len(devices) if isinstance(devices, list) else 0
            _LOGGER.debug(
                "%s: Home Assistant Energy preferences have keys %s, %s source(s), and %s device meter(s), but no usable statistic IDs",
                self.entry.title,
                sorted(str(key) for key in prefs) if isinstance(prefs, dict) else type(prefs).__name__,
                source_count,
                device_count,
            )

        statistic_ids = list(dict.fromkeys(item["id"] for item in items))
        now = dt_util.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        statistics: dict[str, Any] = {}
        if statistic_ids and self.hass.services.has_service("recorder", "get_statistics"):
            # Water and gas both use the volume unit class, but are displayed
            # in L and m³ respectively, so request their converted data apart.
            unit_targets = {
                "electricity": {"energy": "kWh"},
                "water": {"volume": "L"},
                "gas": {"volume": "m³"},
                "heat": {"energy": "kWh"},
            }
            groups: dict[tuple[tuple[str, str], ...], list[str]] = {}
            for item in items:
                signature = tuple(sorted(unit_targets.get(item["resource"], {}).items()))
                groups.setdefault(signature, []).append(item["id"])
            for signature, ids in groups.items():
                try:
                    result = await self.hass.services.async_call(
                        "recorder", "get_statistics",
                        {
                            "statistic_ids": list(dict.fromkeys(ids)),
                            "start_time": start.isoformat(),
                            "end_time": now.isoformat(),
                            "period": "hour",
                            "types": ["change", "sum"],
                            "units": dict(signature),
                        },
                        blocking=True,
                        return_response=True,
                    )
                    if isinstance(result, dict):
                        statistics.update(result.get("statistics", result))
                except Exception as err:  # noqa: BLE001 - keep live values available when recorder statistics are unavailable
                    _LOGGER.debug("%s: couldn't read energy statistics: %s", self.entry.title, err)

        for item in items:
            rows = statistics.get(item["id"], [])
            previous_sum = None
            has_history = False
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict):
                    continue
                stamp = dt_util.parse_datetime(str(row.get("start", "")))
                if stamp is None:
                    continue
                local_stamp = dt_util.as_local(stamp)
                if local_stamp.date() != start.date() or not 0 <= local_stamp.hour < 24:
                    continue
                change = _num(row.get("change"))
                running_sum = _num(row.get("sum"))
                if change is None and running_sum is not None and previous_sum is not None:
                    change = running_sum - previous_sum
                if running_sum is not None:
                    previous_sum = running_sum
                if change is not None:
                    item["hourly"][local_stamp.hour] = round(change, 3)
                    has_history = True
            if has_history:
                item["today"] = round(sum(item["hourly"]), 3)

            rate_id = item.get("rate_id")
            rate_state = self.hass.states.get(rate_id) if rate_id else None
            if rate_state and (rate := _num(rate_state.state)) is not None:
                item["current"] = round(rate, 2)
                item["rate_unit"] = str(rate_state.attributes.get("unit_of_measurement") or "")
            else:
                item["current"] = None

        # A configured whole-home meter is optional in Home Assistant. If its
        # statistic has no hourly rows yet, derive a useful value from the
        # configured supply, storage, and export meters instead of showing an
        # empty Home node.
        home_items = [item for item in items if item["kind"] == "home"]
        if home_items and all(item["today"] is None for item in home_items):
            flow_kinds = {
                "grid_import": 1,
                "solar": 1,
                "battery_discharge": 1,
                "battery_to_home": 1,
                "grid_export": -1,
                "battery_charge": -1,
                "battery_from_grid": -1,
                "battery_from_solar": -1,
            }
            available_flows = [item for item in items if item["kind"] in flow_kinds and item["today"] is not None]
            if available_flows:
                derived_hourly = [
                    max(0.0, sum(flow_kinds[item["kind"]] * item["hourly"][hour] for item in available_flows))
                    for hour in range(24)
                ]
                derived_total = sum(derived_hourly)
                for item in home_items:
                    item["hourly"] = [round(value, 3) for value in derived_hourly]
                    item["today"] = round(derived_total, 3)
                    item["derived"] = True

        self._energy_items = items
        self._energy_watched = watched
        configured_count = (len(sources) if isinstance(sources, list) else 0) + (
            len(devices) if isinstance(devices, list) else 0
        )
        self._energy_data = {
            "items": items,
            "updated": now.isoformat(),
            "error": (
                "Home Assistant has Energy entries, but no meter statistics were recognized."
                if configured_count and not items else None
            ),
        }
        self.push()

    def _phase(self) -> str:
        sun = self.hass.states.get("sun.sun")
        if not sun:
            return "night"
        elev = _num(sun.attributes.get("elevation")) or 0
        rising = bool(sun.attributes.get("rising"))
        if elev < -2:
            return "night"
        if elev < 10:
            return "dawn" if rising else "dusk"
        return "day"

    def _weather(self) -> dict[str, Any] | None:
        w = self.opts.get(OPT_WEATHER)
        st = self.hass.states.get(w) if w else None
        if not st or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        a = st.attributes
        daily = [
            {
                "d": str(f.get("datetime", ""))[:10],
                "low": _num(f.get("templow")),
                "high": _num(f.get("temperature")),
                "cond": f.get("condition"),
                "chance": _num(f.get("precipitation_probability")),
                "mm": _num(f.get("precipitation")),
            }
            for f in self._forecast["daily"][:7]
        ]
        hourly = [
            {
                "t": dt_util.as_local(dt_util.parse_datetime(str(f.get("datetime")))).isoformat()
                if dt_util.parse_datetime(str(f.get("datetime")))
                else str(f.get("datetime")),
                "temp": _num(f.get("temperature")),
                "cond": f.get("condition"),
                "chance": _num(f.get("precipitation_probability")),
            }
            for f in self._forecast["hourly"][:12]
        ]
        today: dict[str, Any] = {}
        if daily and daily[0]["d"] == dt_util.now().date().isoformat():
            today, daily = daily[0], daily[1:]
        return {
            "now": {
                "temp": _num(a.get("temperature")),
                "cond": st.state,
                "hum": _num(a.get("humidity")),
                "wind": _num(a.get("wind_speed")),
                "wind_unit": a.get("wind_speed_unit") or "",
            },
            "today": {"low": today.get("low"), "high": today.get("high"), "chance": today.get("chance")},
            "hourly": hourly,
            "daily": daily,
            "unit": a.get("temperature_unit") or "°",
        }

    def build(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "v": 1,
            "phase": self._phase(),
            "screen_id": self.entry.entry_id,
            "screen_name": self.entry.title,
            "screen_targets": [
                {"id": other.entry.entry_id, "name": other.entry.title, "url": other.page_url()}
                for other in self.hass.data.get(DOMAIN, {}).values()
            ],
            "clock24": bool(self.opts.get(OPT_CLOCK_24, False)),
            "events": self._events,
            "events_more": self._events_more,
            "broadcast_targets": (
                [
                    {"id": other.entry.entry_id, "name": other.entry.title}
                    for other in self.hass.data.get(DOMAIN, {}).values()
                    if other is not self
                ]
                if self.broadcast_url else []
            ),
            "call_targets": (
                [
                    {"id": other.entry.entry_id, "name": other.entry.title}
                    for other in self.hass.data.get(DOMAIN, {}).values()
                    if other is not self and other.broadcast_url
                ]
                if self.broadcast_url else []
            ),
            "chips": [
                chip_for(
                    self.hass.states.get(item["entity_id"]), item["entity_id"], i,
                    bool(self.opts.get(OPT_OPEN_ENTRANCES, False)), item["name_override"], item["icon_override"],
                    replace_text=True,
                ) for i, item in enumerate(self.chip_items)
            ],
        }
        if wx := self._weather():
            data.update(wx)
        if self.cameras:
            data["cameras"] = [{"i": i, "name": _short(self._cam_name(e))} for i, e in enumerate(self.cameras)]
        if self.opts.get(OPT_ENERGY_DASHBOARD, False):
            energy = dict(self._energy_data)
            live_items = []
            for item in self._energy_items:
                live = dict(item)
                state = self.hass.states.get(live.get("rate_id")) if live.get("rate_id") else None
                current = _num(state.state) if state else None
                live["current"] = round(current, 2) if current is not None else None
                live["rate_unit"] = str(state.attributes.get("unit_of_measurement") or "") if state else ""
                soc_state = self.hass.states.get(live.get("soc_id")) if live.get("soc_id") else None
                live["soc"] = _num(soc_state.state) if soc_state else None
                capacity_state = self.hass.states.get(live.get("capacity_id")) if live.get("capacity_id") else None
                live["capacity_value"] = (
                    _num(capacity_state.state) if capacity_state else live.get("capacity")
                )
                live["capacity_unit"] = (
                    str(capacity_state.attributes.get("unit_of_measurement") or "kWh")
                    if capacity_state else "kWh"
                )
                live_items.append(live)
            energy["items"] = live_items
            data["energy"] = energy
        when = self.opts.get(OPT_BUTTONS_WHEN)
        show_buttons = not when or (self.hass.states.get(when) and self.hass.states.get(when).state == "on")
        if show_buttons and self.button_items:
            data["buttons"] = [
                button_for(
                    self.hass.states.get(item["entity_id"]), item["entity_id"], i,
                    item["name_override"], item["icon_override"],
                )
                for i, item in enumerate(self.button_items)
            ]
        if pages := self.pages:
            entrances = bool(self.opts.get(OPT_OPEN_ENTRANCES, False))
            data["pages"] = [
                {
                    "i": n,
                    "key": p["key"],
                    "name": _short(p["name"]),
                    "icon": p["icon"],
                    "buttons": [
                        button_for(
                            self.hass.states.get(item["entity_id"]), item["entity_id"], i,
                            item["name_override"], item["icon_override"],
                        )
                        for i, item in enumerate(p["buttons"])
                    ],
                    "tiles": [
                        chip_for(
                            self.hass.states.get(item["entity_id"]), item["entity_id"], i, entrances,
                            item["name_override"], item["icon_override"],
                        ) for i, item in enumerate(p["tiles"])
                    ],
                    "button_rows": p["button_rows"],
                    "button_row_headers": p["button_row_headers"],
                    "tile_rows": p["tile_rows"],
                    "tile_columns": p["tile_columns"],
                    "tile_row_headers": p["tile_row_headers"],
                    "header": p["header"],
                    "tile_header": p["tile_header"],
                }
                for n, p in enumerate(pages)
            ]
        if self.notices:
            data["notices"] = list(self.notices.values())
        if self.welcome:
            w = self.welcome
            data["welcome"] = {
                "id": w["id"], "name": w["name"], "message": w["message"], "after": w["after"],
                "pulse_until": w["pulse_until"].isoformat() if w["pulse_until"] else None,
                "note": w["note"],
                "cams": [{"i": i, "name": _short(self._cam_name(e))} for i, e in enumerate(w["cameras"])],
            }
        return data

    def _cam_name(self, eid: str) -> str:
        st = self.hass.states.get(eid)
        return (st.name if st else eid.split(".", 1)[-1]).upper()

    # ------------------------------------------------------------------ taps from the page
    async def async_page_action(self, body: dict[str, Any]) -> bool:
        kind = body.get("kind")
        if kind == "note":
            n = self.notices.get(str(body.get("id")))
            if not n or not n.get("tap_clears"):
                return False
            self.clear_notice(n["id"], by="tap")
            return True
        if kind == "welcome":
            if not self.welcome:
                return False
            self.close_welcome(by="tap")
            return True
        if kind == "exit":
            minutes = float(self.opts.get(OPT_RETURN_MIN, DEFAULT_RETURN_MIN))
            await self.async_dismiss(minutes)
            return True
        try:
            i = int(body.get("i"))
        except (TypeError, ValueError):
            return False
        page: dict[str, Any] | None = None
        if body.get("p") is not None:
            # a tap on one of the extra pages (opened from the row above the chips)
            try:
                p = int(body.get("p"))
            except (TypeError, ValueError):
                return False
            pages = self.pages
            if not 0 <= p < len(pages):
                return False
            page = pages[p]
        chips = page["tiles"] if page else self.chip_items
        buttons = page["buttons"] if page else self.button_items
        if kind == "light" and 0 <= i < len(buttons):
            eid = buttons[i]["entity_id"]
            if eid.split(".")[0] != "light":
                return False
            when = self.opts.get(OPT_BUTTONS_WHEN)
            if page is None and when and not (self.hass.states.get(when) and self.hass.states.get(when).state == "on"):
                return False
            state = self.hass.states.get(eid)
            attrs = state.attributes if state else {}
            action = body.get("a")
            value = body.get("v")
            data: dict[str, Any] = {"entity_id": eid}
            if action == "brightness":
                amount = _num(value)
                if amount is None:
                    return False
                data["brightness"] = max(1, min(255, int(amount)))
            elif action == "color_temp":
                kelvin = _num(value)
                modes = attrs.get("supported_color_modes") or []
                if kelvin is None or "color_temp" not in modes:
                    return False
                low = _num(attrs.get("min_color_temp_kelvin")) or 2000
                high = _num(attrs.get("max_color_temp_kelvin")) or 6500
                data["color_temp_kelvin"] = int(max(low, min(high, kelvin)))
            elif action == "color":
                modes = attrs.get("supported_color_modes") or []
                if not any(mode in modes for mode in ("hs", "rgb", "xy", "rgbw", "rgbww")):
                    return False
                if not isinstance(value, list) or len(value) != 3 or any(type(channel) is not int or not 0 <= channel <= 255 for channel in value):
                    return False
                data["rgb_color"] = value
            else:
                return False
            await self.hass.services.async_call("light", "turn_on", data, blocking=False)
            return True
        if kind == "chip" and 0 <= i < len(chips):
            item = chips[i]
            eid = item["entity_id"]
            allowed = {a["a"] for a in actions_for(self.hass.states.get(eid), eid, bool(self.opts.get(OPT_OPEN_ENTRANCES, False)))}
            act = body.get("a")
            if act not in allowed:
                return False
        elif kind == "button" and 0 <= i < len(buttons):
            item = buttons[i]
            eid = item["entity_id"]
            domain = eid.split(".")[0]
            if domain in PRESS_DOMAINS:
                act = "press"
            elif domain == "cover":
                st = self.hass.states.get(eid)
                act = "close" if st and st.state in ("open", "opening") else "open"
            else:
                act = "toggle"
            when = self.opts.get(OPT_BUTTONS_WHEN)
            if page is None and when and not (self.hass.states.get(when) and self.hass.states.get(when).state == "on"):
                return False
        else:
            return False
        if act == "press" and eid.split(".")[0] == "script":
            extra = self._script_variables(item)
            await call_action(
                self.hass,
                eid,
                act,
                {"entity_id": eid, "variables": extra if isinstance(extra, dict) else {}},
            )
        else:
            await call_action(self.hass, eid, act)
        return True

    # ------------------------------------------------------------------ notices
    @callback
    def set_notice(
        self, nid: str, text: str, icon: str, level: str, tint: bool, tap_clears: bool,
        banner_title: str | None = None, banner_message: str | None = None,
    ) -> None:
        if nid not in self.notices and (banner_title or banner_message):
            # The banner only comes with a NEW notice, so an automation can re-send the notice as often as it likes.
            self.banner(banner_message or banner_title or "", banner_title if banner_message else None, icon, 30, level)
        self.notices[nid] = {"id": nid, "text": text, "icon": icon, "level": level, "tint": tint, "tap_clears": tap_clears}
        self._notices_changed()

    @callback
    def clear_notice(self, nid: str | None, by: str = "action") -> None:
        if nid is None:
            gone = list(self.notices)
            self.notices.clear()
        elif self.notices.pop(nid, None) is None:
            return
        else:
            gone = [nid]
        for g in gone:
            # Blueprints listen for this, e.g. so a tapped-away "bins out" notice doesn't come back red later.
            self.hass.bus.async_fire(EVENT_NOTICE_CLEARED, {"id": g, "screen": self.entry.title, "entry_id": self.entry.entry_id, "by": by})
        self._notices_changed()

    @callback
    def _notices_changed(self) -> None:
        self._store.async_delay_save(lambda: dict(self.notices), 2)
        self.push()
        async_dispatcher_send(self.hass, SIGNAL_STATUS.format(self.entry.entry_id))   # the status sensor lists them

    # ------------------------------------------------------------------ welcome home
    async def async_welcome(
        self, name: str, message: str, after: str, pulse_seconds: int, cameras: list[str], seconds: int, note: str
    ) -> None:
        # A welcome display is an explicit request to put content on the screen.
        was_disabled = not self.dashboard_enabled
        self.dashboard_enabled = True
        self.hidden_until = None
        now = dt_util.utcnow()
        if self._welcome_handle:
            self._welcome_handle()
        self.welcome = {
            "id": int(now.timestamp() * 1000), "name": name, "message": message, "after": after, "note": note,
            "pulse_until": now + timedelta(seconds=pulse_seconds) if pulse_seconds else None,
            "cameras": list(cameras)[:WELCOME_MAX_CAMERAS],
        }

        @callback
        def _timeout(_now) -> None:
            self._welcome_handle = None
            self.close_welcome(by="timeout")

        self._welcome_handle = async_call_later(self.hass, seconds, _timeout)
        self.push()
        # Someone is arriving: bring the dashboard back if it was put away with the exit button.
        if (was_disabled or self.status == "hidden") and not self.in_call:
            await self.async_show(force=True)
        else:
            async_dispatcher_send(self.hass, SIGNAL_STATUS.format(self.entry.entry_id))

    @callback
    def close_welcome(self, by: str = "action") -> None:
        if self._welcome_handle:
            self._welcome_handle()
            self._welcome_handle = None
        if not self.welcome:
            return
        self.welcome = None
        self.hass.bus.async_fire(EVENT_WELCOME_CLOSED, {"screen": self.entry.title, "entry_id": self.entry.entry_id, "by": by})
        self.push()

    def welcome_camera(self, i: int) -> str | None:
        """Cameras can only be watched through the screen's address while the welcome screen is up."""
        if not self.welcome or not 0 <= i < len(self.welcome["cameras"]):
            return None
        return self.welcome["cameras"][i]

    def configured_camera(self, i: int) -> str | None:
        cameras = self.cameras
        return cameras[i] if 0 <= i < len(cameras) else None

    # ------------------------------------------------------------------ banners
    @callback
    def banner(self, message: str, title: str | None, icon: str | None, seconds: int, tone: str) -> None:
        self.line.event(
            "banner",
            {"title": title or "", "message": message, "icon": icon or "bell", "seconds": min(int(seconds), BANNER_MAX), "tone": tone},
        )


# ---------------------------------------------------------------------- chips / buttons
BUTTON_DOMAINS = ("light", "switch", "fan", "input_boolean", "script", "scene", "button", "input_button")
def _short(name: str) -> str:
    return name if len(name) <= 22 else name[:21] + "…"


def actions_for(st: State | None, eid: str, entrances: bool = False) -> list[dict[str, str]]:
    if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return []
    if eid.split(".")[0] == COVER_DOMAIN and st.attributes.get("device_class") in ENTRANCE_CLASSES and not entrances:
        return []   # view-only unless "Let chips open gates, garage doors and doors" is on
    domain = eid.split(".")[0]
    s = st.state
    if domain == "media_player":
        return [{"a": "playpause", "label": "Pause" if s == "playing" else "Play"}]
    if domain in TOGGLE_DOMAINS:
        return [{"a": "off", "label": "Turn off"}] if s not in ("off",) else [{"a": "on", "label": "Turn on"}]
    if domain == COVER_DOMAIN:
        acts = [{"a": "open", "label": "Open"}, {"a": "close", "label": "Close"}]
        if s in ("opening", "closing"):
            acts.insert(1, {"a": "stop", "label": "Stop"})
        return acts
    if domain in PRESS_DOMAINS:
        return [{"a": "press", "label": "Run" if domain == "script" else "Activate" if domain == "scene" else "Press"}]
    return []


SERVICES = {
    "on": "turn_on",
    "off": "turn_off",
    "open": "open_cover",
    "close": "close_cover",
    "stop": "stop_cover",
    "playpause": "media_play_pause",
}


async def call_action(hass: HomeAssistant, eid: str, act: str, data: dict[str, Any] | None = None) -> None:
    domain = eid.split(".")[0]
    if act == "toggle":
        await hass.services.async_call("homeassistant", "toggle", data or {"entity_id": eid}, blocking=False)
    elif act == "press":
        svc = {"script": "turn_on", "scene": "turn_on", "button": "press", "input_button": "press"}[domain]
        await hass.services.async_call(domain, svc, data or {"entity_id": eid}, blocking=False)
    else:
        await hass.services.async_call(domain, SERVICES[act], data or {"entity_id": eid}, blocking=False)


def chip_for(st: State | None, eid: str, i: int, entrances: bool = False, name_override: str = "", icon_override: str = "", replace_text: bool = False) -> dict[str, Any]:
    domain = eid.split(".")[0]
    if st is None:
        return {"i": i, "name": eid, "icon": "dot", "text": "–", "tone": "off", "state": "missing"}
    a = st.attributes
    dc = a.get("device_class")
    name = _short(st.name)
    s = st.state
    chip: dict[str, Any] = {
        "i": i,
        "name": name,
        "icon": "dot",
        "text": name,
        "tone": "",
        "state": s.replace("_", " "),
        "changed": st.last_changed.isoformat(),
        "actions": actions_for(st, eid, entrances),
    }
    off = s in (STATE_UNAVAILABLE, STATE_UNKNOWN)
    if domain == "sensor":
        unit = a.get("unit_of_measurement") or ""
        v = _num(s)
        chip["icon"] = {"temperature": "thermo", "humidity": "drop", "power": "bolt", "energy": "bolt", "battery": "battery",
                        "illuminance": "sun", "carbon_dioxide": "leaf", "pm25": "leaf"}.get(dc, "dot")
        if v is not None:
            if unit == "W" and abs(v) >= 1000:
                v, unit = v / 1000, "kW"
            txt = f"{v:.1f}" if (unit in ("°C", "°F", "kW", "kWh") or dc == "temperature") else f"{v:.0f}" if abs(v) >= 10 else f"{v:.1f}".rstrip("0").rstrip(".")
            chip["text"] = f"{txt}{'' if unit in ('°C', '°F') else ' '}{'°' if unit in ('°C', '°F') else unit}".strip()
        else:
            chip["text"] = "–" if off else s
    elif domain == "binary_sensor":
        chip["icon"] = {"door": "door", "garage_door": "garage", "window": "window", "opening": "door", "motion": "person",
                        "occupancy": "person", "presence": "person", "moisture": "drop", "smoke": "alert", "gas": "alert"}.get(dc, "dot")
        if s == "on":
            chip["tone"] = "warn" if dc in ("door", "garage_door", "window", "opening", "moisture", "smoke", "gas", "problem", "safety") else "on"
    elif domain == "alarm_control_panel":
        chip["icon"] = "shieldon" if s.startswith("armed") or s == "triggered" else "shield"
        chip["tone"] = "alert" if s == "triggered" else "on" if s.startswith("armed") else "warn" if s in ("arming", "pending") else ""
        # Panel names are often long model strings: the state says more.
        chip["text"] = "–" if off else {"armed_home": "Armed home", "armed_away": "Armed away", "armed_night": "Armed night",
                                        "armed_vacation": "Armed away", "armed_custom_bypass": "Armed"}.get(s, s.replace("_", " ").capitalize())
    elif domain == "cover":
        moving = s in ("opening", "closing")
        if dc == "gate":
            chip["icon"] = "gate"
            chip["gate"] = {"open": "open", "opening": "opening", "closing": "closing"}.get(s, "closed")
        elif dc == "garage":
            chip["icon"] = "garageopen" if s == "open" else "garage"
        else:
            chip["icon"] = "blinds"
        chip["tone"] = "move" if moving else "warn" if (s == "open" and dc in ("garage", "gate", "door")) else ""
    elif domain == "lock":
        chip["icon"] = "lock" if s == "locked" else "unlock"
        chip["tone"] = "warn" if s in ("unlocked", "open", "jammed") else ""
    elif domain in ("light", "switch", "fan", "input_boolean", "humidifier"):
        chip["icon"] = {"light": "bulb", "fan": "fan", "humidifier": "drop"}.get(domain, "power")
        chip["tone"] = "on" if s == "on" else ""
    elif domain == "climate":
        chip["icon"] = "flame" if s == "heat" else "snow"
        chip["tone"] = "on" if s not in ("off",) and not off else ""
    elif domain in ("person", "device_tracker"):
        chip["icon"] = "person"
        chip["tone"] = "on" if s == "home" else ""
    elif domain == "media_player":
        chip["icon"] = "note"
        chip["tone"] = "on" if s == "playing" else ""
    elif domain in PRESS_DOMAINS:
        chip["icon"] = "play"
    else:
        chip["text"] = f"{name}"
    if off:
        chip["tone"] = "off"
    if name_override.strip():
        if replace_text or chip["text"] == chip["name"]:
            chip["text"] = _short(name_override.strip())
        chip["name"] = _short(name_override.strip())
    if icon_override:
        chip["icon"] = icon_override
    return chip


def button_for(st: State | None, eid: str, i: int, name_override: str = "", icon_override: str = "") -> dict[str, Any]:
    domain = eid.split(".")[0]
    attrs = st.attributes if st else {}
    return {
        "i": i,
        "name": _short(name_override.strip()) if name_override.strip() else _short(st.name) if st else eid,
        "on": bool(st and st.state == "on"),
        "domain": domain,
        "icon": icon_override or ("bulb" if domain == "light" else "fan" if domain == "fan" else "play" if domain in PRESS_DOMAINS else "power"),
        "brightness": attrs.get("brightness"),
        "supported_color_modes": list(attrs.get("supported_color_modes") or []),
        "color_temp_kelvin": attrs.get("color_temp_kelvin"),
        "min_color_temp_kelvin": attrs.get("min_color_temp_kelvin"),
        "max_color_temp_kelvin": attrs.get("max_color_temp_kelvin"),
        "rgb_color": list(attrs["rgb_color"]) if isinstance(attrs.get("rgb_color"), (list, tuple)) else None,
    }
