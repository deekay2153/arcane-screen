"""Set-up wizard: the screen's address -> (Hikvision login) -> install PiPup -> done. Then options pick what to show."""
from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import (
    CONF_ADB_PORT,
    CONF_HA_URL,
    CONF_HIK_PASSWORD,
    CONF_HIK_USER,
    CONF_HOST,
    CONF_KEY,
    CONF_NAME,
    CONF_PLATFORM,
    DEFAULT_ADB_PORT,
    DEFAULT_HEIGHT,
    DEFAULT_RESTART_TIME,
    DEFAULT_RETURN_MIN,
    DEFAULT_WIDTH,
    DOMAIN,
    MAX_BUTTONS,
    MAX_CHIPS,
    MAX_PAGE_BUTTONS,
    MAX_PAGE_TILES,
    MAX_PAGES,
    OPT_BUTTONS,
    OPT_BUTTON_NAMES,
    OPT_BUTTON_ICONS,
    BUTTON_ICONS,
    OPT_PAGES,
    PAGE_ICONS,
    OPT_BUTTONS_WHEN,
    OPT_CALENDARS,
    OPT_CALL,
    OPT_CHIPS,
    OPT_CLOCK_24,
    OPT_OPEN_ENTRANCES,
    OPT_HEIGHT,
    OPT_RESTART_TIME,
    OPT_PIPUP_NOTIFICATIONS,
    OPT_RETURN_MIN,
    OPT_WEATHER,
    OPT_WEATHER_HOURLY,
    OPT_WIDTH,
    PLATFORM_ANDROID,
    PLATFORM_HIKVISION,
)
from .device import Screen, ScreenError


def _default_url(hass) -> str:
    try:
        return get_url(hass, allow_internal=True, allow_external=False, allow_ip=True, prefer_external=False)
    except NoURLAvailableError:
        return "http://homeassistant.local:8123"


class ArcaneScreenFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self._task: asyncio.Task | None = None
        self._error: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HOST].strip())
            self._abort_if_unique_id_configured()
            self.data = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
            if user_input[CONF_PLATFORM] == PLATFORM_HIKVISION:
                return await self.async_step_hikvision()
            return await self.async_step_install()
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="Intercom screen"): str,
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PLATFORM, default=PLATFORM_HIKVISION): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[PLATFORM_HIKVISION, PLATFORM_ANDROID], translation_key="platform"
                    )
                ),
                vol.Required(CONF_ADB_PORT, default=DEFAULT_ADB_PORT): vol.Coerce(int),
                vol.Required(CONF_HA_URL, default=_default_url(self.hass)): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_hikvision(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            screen = Screen(self.hass, self.data[CONF_HOST], self.data[CONF_ADB_PORT], user_input[CONF_HIK_USER], user_input[CONF_HIK_PASSWORD])
            Screen._refused.pop(self.data[CONF_HOST], None)    # a person typing a login again: one fresh attempt
            try:
                ok = await screen.hik_adb_on()
            except ScreenError:
                errors["base"] = "hik_auth"
            else:
                if ok:
                    self.data.update(user_input)
                    return await self.async_step_install()
                errors["base"] = "hik_unreachable"
        schema = vol.Schema(
            {
                vol.Required(CONF_HIK_USER, default="admin"): str,
                vol.Required(CONF_HIK_PASSWORD): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="hikvision", data_schema=schema, errors=errors)

    async def async_step_install(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._task is None:
            screen = Screen(
                self.hass, self.data[CONF_HOST], self.data[CONF_ADB_PORT], self.data.get(CONF_HIK_USER), self.data.get(CONF_HIK_PASSWORD)
            )
            self._task = self.hass.async_create_task(screen.install_pipup())
        if not self._task.done():
            return self.async_show_progress(step_id="install", progress_action="installing", progress_task=self._task)
        try:
            self._task.result()
        except ScreenError as err:
            self._error = str(err)
            self._task = None
            return self.async_show_progress_done(next_step_id="failed")
        except Exception as err:  # noqa: BLE001 - show anything unexpected rather than a spinner forever
            self._error = f"Unexpected error: {err}"
            self._task = None
            return self.async_show_progress_done(next_step_id="failed")
        self._task = None
        return self.async_show_progress_done(next_step_id="finish")

    async def async_step_failed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_install()
        return self.async_show_form(
            step_id="failed", data_schema=vol.Schema({}), description_placeholders={"error": self._error or ""}
        )

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        data = {k: v for k, v in self.data.items() if k != CONF_NAME}
        data[CONF_KEY] = secrets.token_urlsafe(24)
        return self.async_create_entry(
            title=self.data[CONF_NAME],
            data=data,
            options={OPT_RESTART_TIME: DEFAULT_RESTART_TIME, OPT_RETURN_MIN: DEFAULT_RETURN_MIN},
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return ArcaneScreenOptions()


def _entities(domains: list[str] | None = None, multiple: bool = False) -> selector.EntitySelector:
    cfg: dict[str, Any] = {"multiple": multiple}
    if domains:
        cfg["domain"] = domains
    return selector.EntitySelector(selector.EntitySelectorConfig(**cfg))


class ArcaneScreenOptions(OptionsFlow):
    """A menu: the main screen's settings, or the extra pages opened from the row above the chips."""

    def __init__(self) -> None:
        self._page: int | None = None     # index of the page being edited, None = a new one
        self._button_target: tuple[str, int, int] | None = None

    def _pages(self) -> list[dict[str, Any]]:
        return [dict(p) for p in (self.config_entry.options.get(OPT_PAGES) or []) if isinstance(p, dict)]

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["main", "pages", "button_display", "copy_config"])

    def _button_targets(self) -> list[selector.SelectOptionDict]:
        targets: list[selector.SelectOptionDict] = []
        for i, entity_id in enumerate(self.config_entry.options.get(OPT_BUTTONS, []) or []):
            state = self.hass.states.get(entity_id)
            label = state.name if state else entity_id
            targets.append(selector.SelectOptionDict(value=f"main:{i}", label=f"Main · {i + 1}. {label}"))
        for page_i, page in enumerate(self._pages()):
            for button_i, entity_id in enumerate(page.get("buttons", []) or []):
                state = self.hass.states.get(entity_id)
                label = state.name if state else entity_id
                targets.append(selector.SelectOptionDict(
                    value=f"page:{page_i}:{button_i}",
                    label=f"{page.get('name') or 'Page'} · {button_i + 1}. {label}",
                ))
        return targets

    async def async_step_button_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        targets = self._button_targets()
        if user_input is not None:
            try:
                parts = user_input["button"].split(":")
                if parts[0] == "main" and len(parts) == 2:
                    self._button_target = ("main", 0, int(parts[1]))
                elif parts[0] == "page" and len(parts) == 3:
                    self._button_target = ("page", int(parts[1]), int(parts[2]))
                else:
                    raise ValueError
            except (KeyError, ValueError):
                return await self.async_step_init()
            return await self.async_step_button_display_edit()
        fields = {}
        if targets:
            fields[vol.Required("button")] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=targets, mode=selector.SelectSelectorMode.LIST)
            )
        return self.async_show_form(step_id="button_display", data_schema=vol.Schema(fields))

    async def async_step_button_display_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._button_target is None:
            return await self.async_step_init()
        scope, page_i, button_i = self._button_target
        options = dict(self.config_entry.options)
        if scope == "main":
            buttons = list(options.get(OPT_BUTTONS, []) or [])
            names = list(options.get(OPT_BUTTON_NAMES, []) or [])
            icons = list(options.get(OPT_BUTTON_ICONS, []) or [])
            if button_i >= len(buttons):
                return await self.async_step_button_display()
        else:
            pages = self._pages()
            if page_i >= len(pages) or button_i >= len(pages[page_i].get("buttons", []) or []):
                return await self.async_step_button_display()
            names = list(pages[page_i].get("button_names", []) or [])
            icons = list(pages[page_i].get("button_icons", []) or [])
        entity_id = buttons[button_i] if scope == "main" else pages[page_i]["buttons"][button_i]
        state = self.hass.states.get(entity_id)
        button_label = state.name if state else entity_id
        current_name = names[button_i] if button_i < len(names) else ""
        current_icon = icons[button_i] if button_i < len(icons) else ""
        if user_input is not None:
            while len(names) <= button_i:
                names.append("")
            while len(icons) <= button_i:
                icons.append("")
            names[button_i] = str(user_input["name"]).strip()
            icons[button_i] = user_input["icon"]
            if scope == "main":
                options[OPT_BUTTON_NAMES] = names
                options[OPT_BUTTON_ICONS] = icons
            else:
                pages[page_i]["button_names"] = names
                pages[page_i]["button_icons"] = icons
                options[OPT_PAGES] = pages
            self._button_target = None
            return self.async_create_entry(data=options)
        icon_options = [selector.SelectOptionDict(value="", label="Default")]
        icon_options.extend(selector.SelectOptionDict(value=icon, label=icon) for icon in BUTTON_ICONS)
        return self.async_show_form(
            step_id="button_display_edit",
            data_schema=vol.Schema({
                vol.Required("name", default=current_name): str,
                vol.Required("icon", default=current_icon): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=icon_options)
                ),
            }),
            description_placeholders={"button": button_label},
        )

    async def async_step_copy_config(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            if user_input.get("operation") == "export":
                return await self.async_step_export_config()
            return await self.async_step_import_config()
        return self.async_show_form(
            step_id="copy_config",
            data_schema=vol.Schema({
                vol.Required("operation"): selector.SelectSelector(selector.SelectSelectorConfig(
                    options=["export", "import"], translation_key="config_transfer"
                )),
            }),
        )

    async def async_step_export_config(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_init()
        exported = json.dumps(dict(self.config_entry.options), indent=2, ensure_ascii=False)
        return self.async_show_form(
            step_id="export_config",
            data_schema=vol.Schema({
                vol.Required("config_json", default=exported): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }),
        )

    async def async_step_import_config(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                imported = json.loads(user_input["config_json"])
                if not isinstance(imported, dict):
                    raise ValueError
                # Older releases exposed row controls on the main screen. Those controls are now page-only.
                for legacy_key in ("button_rows", "button_row_headers", "tile_rows", "tile_row_headers"):
                    imported.pop(legacy_key, None)
                for key, limit in ((OPT_CHIPS, MAX_CHIPS), (OPT_BUTTONS, MAX_BUTTONS)):
                    if key in imported:
                        if not isinstance(imported[key], list):
                            raise ValueError
                        imported[key] = imported[key][:limit]
                imported[OPT_BUTTON_NAMES] = _parse_button_overrides(
                    imported.get(OPT_BUTTON_NAMES, []), len(imported.get(OPT_BUTTONS, []))
                )
                imported[OPT_BUTTON_ICONS] = _parse_button_overrides(
                    imported.get(OPT_BUTTON_ICONS, []), len(imported.get(OPT_BUTTONS, [])), icons=True
                )
                if OPT_PAGES in imported and (not isinstance(imported[OPT_PAGES], list) or len(imported[OPT_PAGES]) > MAX_PAGES):
                    raise ValueError
                for page in imported.get(OPT_PAGES, []):
                    if not isinstance(page, dict):
                        raise ValueError
                    page_buttons = page.get("buttons", [])
                    if not isinstance(page_buttons, list):
                        raise ValueError
                    page["button_names"] = _parse_button_overrides(page.get("button_names", []), len(page_buttons))
                    page["button_icons"] = _parse_button_overrides(page.get("button_icons", []), len(page_buttons), icons=True)
                if "script_data" in imported and not isinstance(imported["script_data"], dict):
                    raise ValueError
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                errors["base"] = "invalid_import"
            else:
                return self.async_create_entry(data=imported)
        return self.async_show_form(
            step_id="import_config",
            data_schema=vol.Schema({
                vol.Required("config_json"): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            }),
            errors=errors,
        )

    async def async_step_pages(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        pages = self._pages()
        if user_input is not None:
            choice = user_input.get("page", "new")
            if choice == "new":
                if len(pages) >= MAX_PAGES:
                    errors["page"] = "too_many_pages"
                else:
                    self._page = None
                    return await self.async_step_page()
            else:
                self._page = int(choice)
                return await self.async_step_page()
        choices = [
            selector.SelectOptionDict(value=str(i), label=f"{i + 1}. {p.get('name') or 'Page'}") for i, p in enumerate(pages)
        ] + [selector.SelectOptionDict(value="new", label="+ Add a new page")]
        schema = vol.Schema(
            {
                vol.Required("page", default="0" if pages else "new"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.LIST)
                ),
            }
        )
        return self.async_show_form(step_id="pages", data_schema=schema, errors=errors)

    async def async_step_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        pages = self._pages()
        editing = self._page is not None and 0 <= self._page < len(pages)
        cur = pages[self._page] if editing else {}
        if user_input is not None:
            if editing and user_input.get("delete"):
                pages.pop(self._page)
                return self.async_create_entry(data={**self.config_entry.options, OPT_PAGES: pages})
            if len(user_input.get("buttons", [])) > MAX_PAGE_BUTTONS:
                errors["buttons"] = "too_many_page_buttons"
            elif len(user_input.get("tiles", [])) > MAX_PAGE_TILES:
                errors["tiles"] = "too_many_tiles"
            else:
                try:
                    page = {
                        "name": str(user_input.get("name") or "").strip() or "Page",
                        "icon": user_input.get("icon") or "grid",
                        "buttons": list(user_input.get("buttons", [])),
                        "button_names": _parse_button_overrides(cur.get("button_names", []), len(user_input.get("buttons", []))),
                        "button_icons": _parse_button_overrides(cur.get("button_icons", []), len(user_input.get("buttons", [])), icons=True),
                        "tiles": list(user_input.get("tiles", [])),
                        "header": user_input.get("header", "").strip(),
                        "button_rows": _parse_rows(user_input.get("button_rows", "")),
                        "button_row_headers": _parse_headers(user_input.get("button_row_headers", "")),
                        "tile_header": user_input.get("tile_header", "").strip(),
                        "tile_rows": _parse_rows(user_input.get("tile_rows", "")),
                        "tile_row_headers": _parse_headers(user_input.get("tile_row_headers", "")),
                    }
                except (ValueError, json.JSONDecodeError):
                    errors["base"] = "invalid_layout_or_script_data"
                else:
                    if editing:
                        pages.pop(self._page)
                        pos = int(user_input.get("position", self._page + 1)) - 1
                    else:
                        pos = len(pages)
                    pages.insert(max(0, min(pos, len(pages))), page)
                    return self.async_create_entry(data={**self.config_entry.options, OPT_PAGES: pages})

        def sug(key: str) -> dict[str, Any]:
            v = cur.get(key)
            return {"suggested_value": v} if v not in (None, "", []) else {}

        fields: dict[Any, Any] = {
            vol.Required("name", default=cur.get("name", "")): str,
            vol.Required("icon", default=cur.get("icon", "grid")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(PAGE_ICONS), translation_key="page_icon")
            ),
            vol.Optional("buttons", description=sug("buttons")): _entities(None, True),
            vol.Optional("tiles", description=sug("tiles")): _entities(None, True),
            vol.Optional("header", default=cur.get("header", "")): str,
            vol.Optional("button_rows", default=json.dumps(cur.get("button_rows", []))): str,
            vol.Optional("button_row_headers", default=json.dumps(cur.get("button_row_headers", []))): str,
            vol.Optional("tile_header", default=cur.get("tile_header", "")): str,
            vol.Optional("tile_rows", default=json.dumps(cur.get("tile_rows", []))): str,
            vol.Optional("tile_row_headers", default=json.dumps(cur.get("tile_row_headers", []))): str,
        }
        if editing:
            fields[vol.Required("position", default=self._page + 1)] = selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=len(pages), step=1, mode=selector.NumberSelectorMode.BOX)
            )
            fields[vol.Required("delete", default=False)] = bool
        return self.async_show_form(
            step_id="page",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"page": cur.get("name") or "new page"},
        )

    async def async_step_main(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if len(user_input.get(OPT_CHIPS, [])) > MAX_CHIPS:
                errors[OPT_CHIPS] = "too_many_chips"
            elif len(user_input.get(OPT_BUTTONS, [])) > MAX_BUTTONS:
                errors[OPT_BUTTONS] = "too_many_buttons"
            else:
                # the pages are edited on their own screen: keep them
                try:
                    script_data = json.loads(user_input.get("script_data", "{}") or "{}")
                    if not isinstance(script_data, dict):
                        raise ValueError
                    button_names = _parse_button_overrides(
                        self.config_entry.options.get(OPT_BUTTON_NAMES, []), len(user_input.get(OPT_BUTTONS, []))
                    )
                    button_icons = _parse_button_overrides(
                        self.config_entry.options.get(OPT_BUTTON_ICONS, []), len(user_input.get(OPT_BUTTONS, [])), icons=True
                    )
                except (ValueError, json.JSONDecodeError):
                    errors["base"] = "invalid_layout_or_script_data"
                else:
                    return self.async_create_entry(data={
                        **user_input,
                        "script_data": script_data,
                        OPT_BUTTON_NAMES: button_names,
                        OPT_BUTTON_ICONS: button_icons,
                        OPT_PAGES: self._pages(),
                    })
        o = self.config_entry.options

        def opt(key: str, default: Any = None) -> Any:
            v = o.get(key, default)
            return {"suggested_value": v} if v not in (None, "", []) else {}

        schema = vol.Schema(
            {
                vol.Optional(OPT_WEATHER, description=opt(OPT_WEATHER)): _entities(["weather"]),
                vol.Optional(OPT_WEATHER_HOURLY, description=opt(OPT_WEATHER_HOURLY)): _entities(["weather"]),
                vol.Optional(OPT_CALENDARS, description=opt(OPT_CALENDARS)): _entities(["calendar"], True),
                vol.Optional(OPT_CHIPS, description=opt(OPT_CHIPS)): _entities(None, True),
                vol.Optional(OPT_BUTTONS, description=opt(OPT_BUTTONS)): _entities(None, True),
                vol.Optional("script_data", default=json.dumps(o.get("script_data", {}))): str,
                vol.Optional(OPT_BUTTONS_WHEN, description=opt(OPT_BUTTONS_WHEN)): _entities(["input_boolean", "binary_sensor", "switch"]),
                vol.Optional(OPT_CALL, description=opt(OPT_CALL)): _entities(),
                vol.Required(OPT_CLOCK_24, default=o.get(OPT_CLOCK_24, False)): bool,
                vol.Required(OPT_OPEN_ENTRANCES, default=o.get(OPT_OPEN_ENTRANCES, False)): bool,
                vol.Required(OPT_PIPUP_NOTIFICATIONS, default=o.get(OPT_PIPUP_NOTIFICATIONS, True)): bool,
                vol.Required(OPT_RETURN_MIN, default=o.get(OPT_RETURN_MIN, DEFAULT_RETURN_MIN)): vol.All(vol.Coerce(int), vol.Range(min=1, max=240)),
                vol.Required(OPT_RESTART_TIME, default=o.get(OPT_RESTART_TIME, DEFAULT_RESTART_TIME)): selector.TimeSelector(),
                vol.Required(OPT_WIDTH, default=o.get(OPT_WIDTH, DEFAULT_WIDTH)): vol.Coerce(int),
                vol.Required(OPT_HEIGHT, default=o.get(OPT_HEIGHT, DEFAULT_HEIGHT)): vol.Coerce(int),
            }
        )
        return self.async_show_form(step_id="main", data_schema=schema, errors=errors)


def _parse_rows(value: Any) -> list[int]:
    """Row lengths, e.g. [5, 7]. Empty means automatic rows of seven."""
    if not value:
        return []
    rows = json.loads(value) if isinstance(value, str) else value
    if not isinstance(rows, list) or any(type(n) is not int or n < 1 or n > 7 for n in rows):
        raise ValueError("Rows must be a JSON list of numbers from 1 to 7")
    return rows


def _parse_headers(value: Any) -> list[str]:
    """Optional per-row headings; empty strings leave that row unlabelled."""
    if not value:
        return []
    headers = json.loads(value) if isinstance(value, str) else value
    if not isinstance(headers, list) or any(not isinstance(header, str) for header in headers):
        raise ValueError("Row headings must be a JSON list of strings")
    return headers


def _parse_button_overrides(value: Any, button_count: int, icons: bool = False) -> list[str]:
    """Optional per-position button label or icon lists, aligned with the selected button order."""
    if not value:
        return []
    values = json.loads(value) if isinstance(value, str) else value
    if (
        not isinstance(values, list)
        or any(not isinstance(item, str) for item in values)
    ):
        raise ValueError("Button overrides must be a JSON string list aligned with the selected buttons")
    values = [item.strip() for item in values[:button_count]]
    if icons and any(item and item not in BUTTON_ICONS for item in values):
        raise ValueError("Unsupported button icon")
    return values
