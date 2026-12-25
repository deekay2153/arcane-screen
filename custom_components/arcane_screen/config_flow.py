"""Set-up wizard: the screen's address -> (Hikvision login) -> install PiPup -> done. Then options pick what to show."""
from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any
from urllib.parse import urlsplit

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
    DEFAULT_AUTO_MEMORY_TRIM,
    DEFAULT_RESTART_ENABLED,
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
    OPT_BROADCAST_URL,
    OPT_SCREEN_MODE,
    OPT_DASHBOARD_PATH,
    BUTTON_ICONS,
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
    OPT_HEIGHT,
    OPT_RESTART_TIME,
    OPT_RESTART_ENABLED,
    OPT_AUTO_MEMORY_TRIM,
    OPT_RETURN_MIN,
    OPT_WEATHER,
    OPT_WEATHER_HOURLY,
    OPT_WIDTH,
    DEFAULT_SCREEN_MODE,
    DEFAULT_DASHBOARD_PATH,
    PLATFORM_ANDROID,
    PLATFORM_HIKVISION,
)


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
            from .device import Screen, ScreenError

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
            from .device import Screen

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
            options={
                OPT_SCREEN_MODE: DEFAULT_SCREEN_MODE,
                OPT_DASHBOARD_PATH: DEFAULT_DASHBOARD_PATH,
                OPT_RESTART_ENABLED: DEFAULT_RESTART_ENABLED,
                OPT_AUTO_MEMORY_TRIM: DEFAULT_AUTO_MEMORY_TRIM,
                OPT_RESTART_TIME: DEFAULT_RESTART_TIME,
                OPT_RETURN_MIN: DEFAULT_RETURN_MIN,
            },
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
        self._tile_target: tuple[int, int] | None = None
        self._script_entity: str | None = None
        self._script_variable: str | None = None
        self._layout_target: tuple[int, str] | None = None
        self._layout_rows: list[int] = []
        self._layout_headers: list[str] = []
        self._layout_row_index: int | None = None

    def _pages(self) -> list[dict[str, Any]]:
        return [dict(p) for p in (self.config_entry.options.get(OPT_PAGES) or []) if isinstance(p, dict)]

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu_options = ["main", "pages", "copy_config"]
        if self._button_targets():
            menu_options.insert(2, "button_display")
        if self.config_entry.options.get(OPT_CHIPS):
            menu_options.insert(2, "chip_display")
        if any(page.get("tiles") for page in self._pages()):
            menu_options.insert(3 if self._button_targets() else 2, "tile_display")
        if self._script_entities():
            menu_options.insert(-1, "script_data_ui")
        if self._pages():
            menu_options.insert(-1, "page_layout")
        return self.async_show_menu(step_id="init", menu_options=menu_options)

    def _script_entities(self) -> list[selector.SelectOptionDict]:
        entity_ids = list(self.config_entry.options.get(OPT_BUTTONS, []) or [])
        for page in self._pages():
            entity_ids.extend(page.get("buttons", []) or [])
        options = []
        for entity_id in dict.fromkeys(eid for eid in entity_ids if isinstance(eid, str) and eid.startswith("script.")):
            state = self.hass.states.get(entity_id)
            options.append(selector.SelectOptionDict(value=entity_id, label=state.name if state else entity_id))
        return options

    async def async_step_script_data_ui(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        targets = self._script_entities()
        if user_input is not None:
            self._script_entity = user_input["script"]
            return await self.async_step_script_variables()
        return self.async_show_form(
            step_id="script_data_ui",
            data_schema=vol.Schema({
                vol.Required("script"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=targets, mode=selector.SelectSelectorMode.LIST)
                ),
            }) if targets else vol.Schema({}),
        )

    async def async_step_script_variables(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._script_entity is None:
            return await self.async_step_init()
        script_data = self.config_entry.options.get("script_data", {})
        current = script_data.get(self._script_entity, {}) if isinstance(script_data, dict) else {}
        variables = list(current) if isinstance(current, dict) else []
        choices = [selector.SelectOptionDict(value="new", label="+ Add a variable")]
        choices.extend(selector.SelectOptionDict(value=f"existing:{i}", label=str(key)) for i, key in enumerate(variables))
        if user_input is not None:
            choice = user_input["variable"]
            if choice == "new":
                self._script_variable = None
            else:
                try:
                    self._script_variable = variables[int(choice.split(":", 1)[1])]
                except (ValueError, IndexError):
                    return await self.async_step_script_data_ui()
            return await self.async_step_script_variable_edit()
        return self.async_show_form(
            step_id="script_variables",
            data_schema=vol.Schema({
                vol.Required("variable"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.LIST)
                ),
            }),
            description_placeholders={"script": self._script_entity},
        )

    async def async_step_script_variable_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._script_entity is None:
            return await self.async_step_init()
        errors: dict[str, str] = {}
        options = dict(self.config_entry.options)
        all_data = options.get("script_data", {})
        script_values = all_data.get(self._script_entity, {}) if isinstance(all_data, dict) else {}
        current = dict(script_values) if isinstance(script_values, dict) else {}
        existing_value = current.get(self._script_variable) if self._script_variable is not None else ""
        current_type = (
            "boolean" if isinstance(existing_value, bool)
            else "number" if isinstance(existing_value, (int, float))
            else "text" if isinstance(existing_value, str)
            else "json"
        )
        if user_input is not None:
            key = str(user_input.get("key") or "").strip()
            if user_input.get("delete") and self._script_variable is not None:
                current.pop(self._script_variable, None)
            elif not key:
                errors["base"] = "invalid_script_variable"
            else:
                try:
                    value_type = user_input["value_type"]
                    raw = user_input.get("value", "")
                    if value_type == "text":
                        value: Any = raw
                    else:
                        value = json.loads(raw)
                        if value_type == "number" and type(value) not in (int, float):
                            raise ValueError
                        if value_type == "boolean" and type(value) is not bool:
                            raise ValueError
                except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                    errors["base"] = "invalid_script_variable"
                else:
                    if self._script_variable and self._script_variable != key:
                        current.pop(self._script_variable, None)
                    current[key] = value
            if not errors:
                all_data = dict(all_data) if isinstance(all_data, dict) else {}
                all_data[self._script_entity] = current
                options["script_data"] = all_data
                self._script_entity = None
                self._script_variable = None
                return self.async_create_entry(data=options)
        default_value = (
            existing_value if isinstance(existing_value, str)
            else json.dumps(existing_value, ensure_ascii=False) if self._script_variable is not None else ""
        )
        fields: dict[Any, Any] = {
            vol.Required("key", default=self._script_variable or ""): str,
            vol.Required("value_type", default=current_type): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["text", "number", "boolean", "json"], translation_key="script_value_type")
            ),
            vol.Required("value", default=default_value): selector.TextSelector(
                selector.TextSelectorConfig(multiline=True)
            ),
        }
        if self._script_variable is not None:
            fields[vol.Required("delete", default=False)] = bool
        return self.async_show_form(
            step_id="script_variable_edit",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"script": self._script_entity},
        )

    async def async_step_page_layout(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        pages = self._pages()
        choices = []
        for i, page in enumerate(pages):
            name = page.get("name") or f"Page {i + 1}"
            choices.append(selector.SelectOptionDict(value=f"{i}:buttons", label=f"{name} · Buttons"))
            choices.append(selector.SelectOptionDict(value=f"{i}:tiles", label=f"{name} · Entities"))
        if user_input is not None:
            try:
                page_i_text, section = user_input["section"].split(":", 1)
                page_i = int(page_i_text)
                page = pages[page_i]
                if section not in ("buttons", "tiles"):
                    raise ValueError
            except (KeyError, ValueError, IndexError):
                return await self.async_step_init()
            rows_key = "button_rows" if section == "buttons" else "tile_rows"
            headers_key = "button_row_headers" if section == "buttons" else "tile_row_headers"
            try:
                self._layout_rows = _parse_rows(page.get(rows_key, []))
                self._layout_headers = _parse_headers(page.get(headers_key, []))[:len(self._layout_rows)]
                self._layout_headers.extend([""] * (len(self._layout_rows) - len(self._layout_headers)))
            except (ValueError, json.JSONDecodeError):
                self._layout_rows, self._layout_headers = [], []
            self._layout_target = (page_i, section)
            return await self.async_step_page_layout_rows()
        return self.async_show_form(
            step_id="page_layout",
            data_schema=vol.Schema({
                vol.Required("section"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.LIST)
                ),
            }) if choices else vol.Schema({}),
        )

    async def async_step_page_layout_rows(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._layout_target is None:
            return await self.async_step_init()
        if user_input is not None:
            selection = user_input["row"]
            if selection == "done":
                pages = self._pages()
                page_i, section = self._layout_target
                if page_i >= len(pages):
                    return await self.async_step_init()
                rows_key = "button_rows" if section == "buttons" else "tile_rows"
                headers_key = "button_row_headers" if section == "buttons" else "tile_row_headers"
                pages[page_i][rows_key] = list(self._layout_rows)
                pages[page_i][headers_key] = list(self._layout_headers[:len(self._layout_rows)])
                options = {**self.config_entry.options, OPT_PAGES: pages}
                self._layout_target = None
                return self.async_create_entry(data=options)
            if selection == "add":
                self._layout_row_index = None
            else:
                try:
                    self._layout_row_index = int(selection.split(":", 1)[1])
                    if not 0 <= self._layout_row_index < len(self._layout_rows):
                        raise ValueError
                except (ValueError, IndexError):
                    return await self.async_step_page_layout()
            return await self.async_step_page_layout_row()
        choices = [
            selector.SelectOptionDict(
                value=f"edit:{i}",
                label=f"Row {i + 1}: {size} {self._layout_target[1]}"
                + (f" · {self._layout_headers[i]}" if i < len(self._layout_headers) and self._layout_headers[i] else ""),
            )
            for i, size in enumerate(self._layout_rows)
        ]
        choices.extend([
            selector.SelectOptionDict(value="add", label="+ Add a row"),
            selector.SelectOptionDict(value="done", label="Save layout"),
        ])
        return self.async_show_form(
            step_id="page_layout_rows",
            data_schema=vol.Schema({
                vol.Required("row"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.LIST)
                ),
            }),
        )

    async def async_step_page_layout_row(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._layout_target is None:
            return await self.async_step_init()
        index = self._layout_row_index
        if user_input is not None:
            if user_input.get("delete") and index is not None:
                self._layout_rows.pop(index)
                if index < len(self._layout_headers):
                    self._layout_headers.pop(index)
            else:
                size = int(user_input["size"])
                header = str(user_input.get("header") or "").strip()
                if index is None:
                    self._layout_rows.append(size)
                    self._layout_headers.append(header)
                else:
                    self._layout_rows[index] = size
                    while len(self._layout_headers) <= index:
                        self._layout_headers.append("")
                    self._layout_headers[index] = header
            return await self.async_step_page_layout_rows()
        is_buttons = self._layout_target[1] == "buttons"
        default_size = self._layout_rows[index] if index is not None else 7
        default_header = self._layout_headers[index] if index is not None and index < len(self._layout_headers) else ""
        fields: dict[Any, Any] = {
            vol.Required("size", default=default_size): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=7, step=1, mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Required("header", default=default_header): str,
        }
        if index is not None:
            fields[vol.Required("delete", default=False)] = bool
        return self.async_show_form(
            step_id="page_layout_row",
            data_schema=vol.Schema(fields),
            description_placeholders={"item_type": "buttons" if is_buttons else "entities"},
        )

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
            names[button_i] = str(user_input.get("name") or "").strip()
            icons[button_i] = str(user_input.get("icon") or "")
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
                vol.Optional("name", default=current_name): str,
                vol.Optional("icon", default=current_icon): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=icon_options)
                ),
            }),
            description_placeholders={"button": button_label},
        )

    async def async_step_chip_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        chips = list(self.config_entry.options.get(OPT_CHIPS, []) or [])
        if user_input is not None:
            try:
                index = int(user_input["chip"])
                if not 0 <= index < len(chips):
                    raise ValueError
            except (KeyError, ValueError):
                return await self.async_step_init()
            self._tile_target = (-1, index)
            return await self.async_step_chip_display_edit()
        targets = []
        for i, entity_id in enumerate(chips):
            state = self.hass.states.get(entity_id)
            targets.append(selector.SelectOptionDict(value=str(i), label=f"{i + 1}. {state.name if state else entity_id}"))
        return self.async_show_form(step_id="chip_display", data_schema=vol.Schema({
            vol.Required("chip"): selector.SelectSelector(selector.SelectSelectorConfig(options=targets, mode=selector.SelectSelectorMode.LIST)),
        }))

    async def async_step_chip_display_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._tile_target is None or self._tile_target[0] != -1:
            return await self.async_step_init()
        _, index = self._tile_target
        options = dict(self.config_entry.options)
        chips = list(options.get(OPT_CHIPS, []) or [])
        if not 0 <= index < len(chips):
            return await self.async_step_chip_display()
        names = list(options.get(OPT_CHIP_NAMES, []) or [])
        icons = list(options.get(OPT_CHIP_ICONS, []) or [])
        current_name = names[index] if index < len(names) else ""
        current_icon = icons[index] if index < len(icons) else ""
        state = self.hass.states.get(chips[index])
        label = state.name if state else chips[index]
        if user_input is not None:
            while len(names) <= index: names.append("")
            while len(icons) <= index: icons.append("")
            names[index] = str(user_input.get("name") or "").strip()
            icons[index] = str(user_input.get("icon") or "")
            options[OPT_CHIP_NAMES] = names
            options[OPT_CHIP_ICONS] = icons
            self._tile_target = None
            return self.async_create_entry(data=options)
        icon_options = [selector.SelectOptionDict(value="", label="Default")]
        icon_options.extend(selector.SelectOptionDict(value=icon, label=icon) for icon in BUTTON_ICONS)
        return self.async_show_form(step_id="chip_display_edit", data_schema=vol.Schema({
            vol.Optional("name", default=current_name): str,
            vol.Optional("icon", default=current_icon): selector.SelectSelector(selector.SelectSelectorConfig(options=icon_options)),
        }), description_placeholders={"chip": label})

    def _tile_targets(self) -> list[selector.SelectOptionDict]:
        targets = []
        for page_i, page in enumerate(self._pages()):
            for tile_i, entity_id in enumerate(page.get("tiles", []) or []):
                state = self.hass.states.get(entity_id)
                label = state.name if state else entity_id
                targets.append(selector.SelectOptionDict(
                    value=f"{page_i}:{tile_i}", label=f"{page.get('name') or 'Page'} · {tile_i + 1}. {label}"
                ))
        return targets

    async def async_step_tile_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        targets = self._tile_targets()
        if user_input is not None:
            try:
                page_i, tile_i = (int(part) for part in user_input["tile"].split(":"))
                if page_i >= len(self._pages()) or tile_i >= len(self._pages()[page_i].get("tiles", []) or []):
                    raise ValueError
                self._tile_target = (page_i, tile_i)
            except (KeyError, ValueError):
                return await self.async_step_init()
            return await self.async_step_tile_display_edit()
        return self.async_show_form(step_id="tile_display", data_schema=vol.Schema({
            vol.Required("tile"): selector.SelectSelector(selector.SelectSelectorConfig(options=targets, mode=selector.SelectSelectorMode.LIST)),
        }))

    async def async_step_tile_display_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._tile_target is None:
            return await self.async_step_init()
        page_i, tile_i = self._tile_target
        pages = self._pages()
        if page_i >= len(pages) or tile_i >= len(pages[page_i].get("tiles", []) or []):
            return await self.async_step_tile_display()
        page = pages[page_i]
        names = list(page.get(OPT_PAGE_TILE_NAMES, []) or [])
        icons = list(page.get(OPT_PAGE_TILE_ICONS, []) or [])
        current_name = names[tile_i] if tile_i < len(names) else ""
        current_icon = icons[tile_i] if tile_i < len(icons) else ""
        entity_id = page["tiles"][tile_i]
        state = self.hass.states.get(entity_id)
        label = state.name if state else entity_id
        if user_input is not None:
            while len(names) <= tile_i: names.append("")
            while len(icons) <= tile_i: icons.append("")
            names[tile_i] = str(user_input.get("name") or "").strip()
            icons[tile_i] = str(user_input.get("icon") or "")
            page[OPT_PAGE_TILE_NAMES] = names
            page[OPT_PAGE_TILE_ICONS] = icons
            self._tile_target = None
            return self.async_create_entry(data={**self.config_entry.options, OPT_PAGES: pages})
        icon_options = [selector.SelectOptionDict(value="", label="Default")]
        icon_options.extend(selector.SelectOptionDict(value=icon, label=icon) for icon in BUTTON_ICONS)
        return self.async_show_form(step_id="tile_display_edit", data_schema=vol.Schema({
            vol.Optional("name", default=current_name): str,
            vol.Optional("icon", default=current_icon): selector.SelectSelector(selector.SelectSelectorConfig(options=icon_options)),
        }), description_placeholders={"tile": label})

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
                if OPT_BROADCAST_URL in imported:
                    imported[OPT_BROADCAST_URL] = _parse_broadcast_url(imported[OPT_BROADCAST_URL])
                # Older releases exposed row controls on the main screen. Those controls are now page-only.
                for legacy_key in ("button_rows", "button_row_headers", "tile_rows", "tile_row_headers"):
                    imported.pop(legacy_key, None)
                for key, limit in ((OPT_CHIPS, MAX_CHIPS), (OPT_BUTTONS, MAX_BUTTONS)):
                    if key in imported:
                        if not isinstance(imported[key], list):
                            raise ValueError
                        imported[key] = imported[key][:limit]
                if OPT_CAMERAS in imported and (
                    not isinstance(imported[OPT_CAMERAS], list)
                    or any(not isinstance(eid, str) or not eid.startswith("camera.") for eid in imported[OPT_CAMERAS])
                ):
                    raise ValueError
                for key in (OPT_CHIP_NAMES, OPT_CHIP_ICONS):
                    imported[key] = _parse_button_overrides(imported.get(key, []), len(imported.get(OPT_CHIPS, [])), icons=key == OPT_CHIP_ICONS)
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
                    if page.get("tile_columns", 2) not in (2, 4, "2", "4"):
                        raise ValueError
                    page["tile_columns"] = int(page.get("tile_columns", 2))
                    page_buttons = page.get("buttons", [])
                    if not isinstance(page_buttons, list):
                        raise ValueError
                    page["button_names"] = _parse_button_overrides(page.get("button_names", []), len(page_buttons))
                    page["button_icons"] = _parse_button_overrides(page.get("button_icons", []), len(page_buttons), icons=True)
                    page[OPT_PAGE_TILE_NAMES] = _parse_button_overrides(page.get(OPT_PAGE_TILE_NAMES, []), len(page.get("tiles", [])))
                    page[OPT_PAGE_TILE_ICONS] = _parse_button_overrides(page.get(OPT_PAGE_TILE_ICONS, []), len(page.get("tiles", [])), icons=True)
                    page["button_rows"] = _parse_rows(page.get("button_rows", []))
                    page["button_row_headers"] = _parse_headers(page.get("button_row_headers", []))
                    page["tile_rows"] = _parse_rows(page.get("tile_rows", []))
                    page["tile_row_headers"] = _parse_headers(page.get("tile_row_headers", []))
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
                        OPT_PAGE_VISIBLE: bool(user_input.get(OPT_PAGE_VISIBLE, True)),
                        "buttons": list(user_input.get("buttons", [])),
                        "button_names": _parse_button_overrides(cur.get("button_names", []), len(user_input.get("buttons", []))),
                        "button_icons": _parse_button_overrides(cur.get("button_icons", []), len(user_input.get("buttons", [])), icons=True),
                        "tiles": list(user_input.get("tiles", [])),
                        "tile_columns": int(user_input.get("tile_columns", 2)),
                        OPT_PAGE_TILE_NAMES: _parse_button_overrides(cur.get(OPT_PAGE_TILE_NAMES, []), len(user_input.get("tiles", []))),
                        OPT_PAGE_TILE_ICONS: _parse_button_overrides(cur.get(OPT_PAGE_TILE_ICONS, []), len(user_input.get("tiles", [])), icons=True),
                        "header": str(user_input.get("header") or "").strip(),
                        "button_rows": _parse_rows(cur.get("button_rows", [])),
                        "button_row_headers": _parse_headers(cur.get("button_row_headers", [])),
                        "tile_header": str(user_input.get("tile_header") or "").strip(),
                        "tile_rows": _parse_rows(cur.get("tile_rows", [])),
                        "tile_row_headers": _parse_headers(cur.get("tile_row_headers", [])),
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
            vol.Optional("tile_columns", default=str(cur.get("tile_columns", 2))): selector.SelectSelector(
                selector.SelectSelectorConfig(options=[
                    selector.SelectOptionDict(value="2", label="2 columns"),
                    selector.SelectOptionDict(value="4", label="4 columns"),
                ])
            ),
            vol.Optional(OPT_PAGE_VISIBLE, default=cur.get(OPT_PAGE_VISIBLE, True)): bool,
            vol.Optional("header", default=None, description=sug("header")): vol.Any(str, None),
            vol.Optional("tile_header", default=None, description=sug("tile_header")): vol.Any(str, None),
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
                    broadcast_url = _parse_broadcast_url(user_input.get(OPT_BROADCAST_URL, ""))
                except ValueError:
                    errors["base"] = "invalid_broadcast_url"
                else:
                    try:
                        dashboard_path = _parse_dashboard_path(user_input.get(OPT_DASHBOARD_PATH, DEFAULT_DASHBOARD_PATH))
                    except ValueError:
                        errors["base"] = "invalid_dashboard_path"
                    else:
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
                            chip_names = _parse_button_overrides(
                                self.config_entry.options.get(OPT_CHIP_NAMES, []), len(user_input.get(OPT_CHIPS, []))
                            )
                            chip_icons = _parse_button_overrides(
                                self.config_entry.options.get(OPT_CHIP_ICONS, []), len(user_input.get(OPT_CHIPS, [])), icons=True
                            )
                        except (ValueError, json.JSONDecodeError):
                            errors["base"] = "invalid_layout_or_script_data"
                        else:
                            return self.async_create_entry(data={
                                **user_input,
                                OPT_BROADCAST_URL: broadcast_url,
                                OPT_DASHBOARD_PATH: dashboard_path,
                                "script_data": script_data,
                                OPT_BUTTON_NAMES: button_names,
                                OPT_BUTTON_ICONS: button_icons,
                                OPT_CHIP_NAMES: chip_names,
                                OPT_CHIP_ICONS: chip_icons,
                                OPT_PAGES: self._pages(),
                            })
        o = self.config_entry.options

        existing_broadcast_url = o.get(OPT_BROADCAST_URL)
        if existing_broadcast_url is None:
            try:
                parsed = urlsplit(self.config_entry.data.get(CONF_HA_URL, ""))
                existing_broadcast_url = self.config_entry.data.get(CONF_HA_URL, "") if parsed.scheme == "https" else ""
            except ValueError:
                existing_broadcast_url = ""

        def opt(key: str, default: Any = None) -> Any:
            v = o.get(key, default)
            return {"suggested_value": v} if v not in (None, "", []) else {}

        schema = vol.Schema(
            {
                vol.Optional(OPT_WEATHER, description=opt(OPT_WEATHER)): _entities(["weather"]),
                vol.Optional(OPT_WEATHER_HOURLY, description=opt(OPT_WEATHER_HOURLY)): _entities(["weather"]),
                vol.Optional(OPT_CALENDARS, description=opt(OPT_CALENDARS)): _entities(["calendar"], True),
                vol.Optional(OPT_CAMERAS, description=opt(OPT_CAMERAS)): _entities(["camera"], True),
                vol.Required(OPT_ENERGY_DASHBOARD, default=o.get(OPT_ENERGY_DASHBOARD, False)): bool,
                vol.Optional(OPT_CHIPS, description=opt(OPT_CHIPS)): _entities(None, True),
                vol.Optional(OPT_BUTTONS, description=opt(OPT_BUTTONS)): _entities(None, True),
                vol.Optional("script_data", default=json.dumps(o.get("script_data", {}))): str,
                vol.Optional(OPT_BUTTONS_WHEN, description=opt(OPT_BUTTONS_WHEN)): _entities(["input_boolean", "binary_sensor", "switch"]),
                vol.Optional(OPT_CALL, description=opt(OPT_CALL)): _entities(),
                vol.Required(OPT_CLOCK_24, default=o.get(OPT_CLOCK_24, False)): bool,
                vol.Required(OPT_OPEN_ENTRANCES, default=o.get(OPT_OPEN_ENTRANCES, False)): bool,
                vol.Optional(OPT_BROADCAST_URL, default=existing_broadcast_url): str,
                vol.Required(OPT_SCREEN_MODE, default=o.get(OPT_SCREEN_MODE, DEFAULT_SCREEN_MODE)): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["arcane", "home_assistant"], translation_key="screen_mode"
                    )
                ),
                vol.Optional(OPT_DASHBOARD_PATH, default=o.get(OPT_DASHBOARD_PATH, DEFAULT_DASHBOARD_PATH)): str,
                vol.Required(OPT_RETURN_MIN, default=o.get(OPT_RETURN_MIN, DEFAULT_RETURN_MIN)): vol.All(vol.Coerce(int), vol.Range(min=1, max=240)),
                vol.Required(OPT_RESTART_ENABLED, default=o.get(OPT_RESTART_ENABLED, DEFAULT_RESTART_ENABLED)): bool,
                vol.Required(OPT_AUTO_MEMORY_TRIM, default=o.get(OPT_AUTO_MEMORY_TRIM, DEFAULT_AUTO_MEMORY_TRIM)): bool,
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


def _parse_broadcast_url(value: Any) -> str:
    """Normalize the optional HTTPS Home Assistant origin used by voice and screen calls."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except ValueError as err:
        raise ValueError("Invalid broadcast URL") from err
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Broadcast URL must be an HTTPS origin")
    host = parsed.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    return f"https://{host}{f':{port}' if port is not None else ''}"


def _parse_dashboard_path(value: Any) -> str:
    """Accept only a local Home Assistant dashboard route, never credentials or another host."""
    raw = str(value or DEFAULT_DASHBOARD_PATH).strip()
    try:
        parsed = urlsplit(raw)
    except ValueError as err:
        raise ValueError("Invalid Home Assistant dashboard path") from err
    if (
        not raw.startswith("/")
        or raw.startswith("//")
        or parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or "\\" in raw
    ):
        raise ValueError("Enter a Home Assistant dashboard path, such as /lovelace/0")
    return raw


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
