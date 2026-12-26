"""Set-up wizard: the screen's address -> (Hikvision login) -> install PiPup -> done. Then options pick what to show."""
from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol
import yaml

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
    OPT_SCRIPT_INSTANCES,
    OPT_SCRIPT_DATA_INSTANCES,
    OPT_ITEM_ORDER,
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
        self._button_target: tuple[str, int, str | int] | None = None
        self._tile_target: tuple[str | int, str | int] | None = None
        self._script_entity: str | None = None
        self._script_target_key: str | None = None
        self._script_target: dict[str, Any] | None = None
        self._script_new_instance: dict[str, Any] | None = None
        self._order_section: str | None = None
        self._layout_target: tuple[int, str] | None = None
        self._layout_rows: list[int] = []
        self._layout_headers: list[str] = []
        self._layout_row_index: int | None = None

    def _pages(self) -> list[dict[str, Any]]:
        pages = [dict(p) for p in (self.config_entry.options.get(OPT_PAGES) or []) if isinstance(p, dict)]
        for index, page in enumerate(pages):
            page.setdefault("id", f"legacy-page-{index}")
        return pages

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu_options = ["main", "general", "pages", "add_script", "copy_config"]
        if self._button_targets():
            menu_options.insert(2, "button_display")
        if self.config_entry.options.get(OPT_CHIPS) or any(
            isinstance(item, dict) and item.get("scope") == "main_chip"
            for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []
        ):
            menu_options.insert(2, "chip_display")
        if any(page.get("tiles") for page in self._pages()) or any(
            isinstance(item, dict) and item.get("scope") == "page_tile"
            for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []
        ):
            menu_options.insert(3 if self._button_targets() else 2, "tile_display")
        menu_options.insert(-1, "script_data_ui")
        if self._reorder_sections():
            menu_options.insert(-1, "reorder_items")
        if self._pages():
            menu_options.insert(-1, "page_layout")
        return self.async_show_menu(step_id="init", menu_options=menu_options)

    def _script_targets(self) -> list[dict[str, Any]]:
        """Return every configured script occurrence, including duplicates."""
        options = self.config_entry.options
        targets: list[dict[str, Any]] = []

        def append(entity_id: Any, key: str, scope: str, location: str, custom_name: str = "") -> None:
            if not isinstance(entity_id, str) or not entity_id.startswith("script."):
                return
            state = self.hass.states.get(entity_id)
            default_name = state.name if state else entity_id
            name = custom_name or default_name
            targets.append({"key": key, "entity_id": entity_id, "scope": scope, "label": f"{location}: {name}"})

        for scope, option_key, label, name_key in (
            ("main_button", OPT_BUTTONS, "Main buttons", OPT_BUTTON_NAMES),
            ("main_chip", OPT_CHIPS, "Main chips", OPT_CHIP_NAMES),
        ):
            entities = list(options.get(option_key, []) or [])
            names = list(options.get(name_key, []) or [])
            for index, entity_id in enumerate(entities):
                append(entity_id, f"main:{scope}:{index}", scope, f"{label} {index + 1}", names[index] if index < len(names) else "")
        pages = self._pages()
        for page_index, page in enumerate(pages):
            page_id = str(page.get("id") or f"legacy-page-{page_index}")
            for scope, field, label, name_key in (
                ("page_button", "buttons", "buttons", "button_names"),
                ("page_tile", "tiles", "entities", OPT_PAGE_TILE_NAMES),
            ):
                entities = list(page.get(field, []) or [])
                names = list(page.get(name_key, []) or [])
                for index, entity_id in enumerate(entities):
                    append(entity_id, f"page:{page_id}:{scope}:{index}", scope,
                           f"{page.get('name') or f'Page {page_index + 1}'} {label} {index + 1}",
                           names[index] if index < len(names) else "")
        instance_counts: dict[str, int] = {}
        for item in options.get(OPT_SCRIPT_INSTANCES, []) or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            scope = str(item.get("scope") or "")
            location = {"main_button": "Main buttons", "main_chip": "Main chips", "page_button": "Page buttons", "page_tile": "Page entities"}.get(scope, "Page")
            if item.get("page_id"):
                page = next((p for p in pages if str(p.get("id")) == str(item["page_id"])), {})
                location = f"{page.get('name') or 'Page'} {location}"
            entity_id = item.get("entity_id")
            if isinstance(entity_id, str):
                instance_counts[entity_id] = instance_counts.get(entity_id, 0) + 1
                suffix = f" · extra {instance_counts[entity_id]}"
            else:
                suffix = " · extra"
            append(entity_id, f"instance:{item['id']}", scope, f"{location}{suffix}", str(item.get("name") or ""))
        return targets

    @staticmethod
    def _parse_script_yaml(raw: str, entity_id: str) -> dict[str, Any]:
        parsed = yaml.safe_load(raw or "{}")
        if parsed is None:
            return {}
        if not isinstance(parsed, dict):
            raise ValueError("Script variables must be a YAML mapping")
        # Accept the script entity wrapper and Home Assistant service's data wrapper.
        if entity_id in parsed and isinstance(parsed[entity_id], dict) and len(parsed) == 1:
            parsed = parsed[entity_id]
        if "data" in parsed and len(parsed) == 1:
            if parsed["data"] is None:
                parsed = {}
            elif isinstance(parsed["data"], dict):
                parsed = parsed["data"]
            else:
                raise ValueError("The data block must be a YAML mapping")
        return parsed

    async def async_step_script_data_ui(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        targets = self._script_targets()
        if user_input is not None:
            selected = user_input.get("script")
            if selected == "add":
                return await self.async_step_script_add()
            self._script_target = next((target for target in targets if target["key"] == selected), None)
            if self._script_target is None:
                return await self.async_step_script_data_ui()
            self._script_entity = self._script_target["entity_id"]
            self._script_target_key = self._script_target["key"]
            return await self.async_step_script_yaml()
        choices = [selector.SelectOptionDict(value="add", label="+ Add another script button or chip")]
        choices.extend(selector.SelectOptionDict(value=target["key"], label=target["label"]) for target in targets)
        return self.async_show_form(
            step_id="script_data_ui",
            data_schema=vol.Schema({
                vol.Required("script"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.LIST)
                ),
            }),
        )

    async def async_step_add_script(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start the duplicate-capable script occurrence flow from the options menu."""
        return await self.async_step_script_add(user_input)

    async def async_step_script_add(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            entity_id = str(user_input.get("entity_id") or "")
            scope = str(user_input.get("scope") or "")
            page_id = str(user_input.get("page_id") or "")
            valid_scopes = {"main_button", "main_chip", "page_button", "page_tile"}
            pages = self._pages()
            if not entity_id.startswith("script.") or scope not in valid_scopes:
                errors["base"] = "invalid_script_variable"
            elif scope.startswith("page_") and not any(str(page.get("id")) == page_id for page in pages):
                errors["base"] = "invalid_script_variable"
            else:
                # Count the selected entities and added instances at the chosen placement.
                if scope == "main_button":
                    count = len(self.config_entry.options.get(OPT_BUTTONS, []) or [])
                elif scope == "main_chip":
                    count = len(self.config_entry.options.get(OPT_CHIPS, []) or [])
                else:
                    page = next((p for p in pages if str(p.get("id")) == page_id), {})
                    count = len(page.get("buttons" if scope == "page_button" else "tiles", []) or [])
                count += sum(1 for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []
                             if isinstance(item, dict) and item.get("scope") == scope and item.get("page_id", "") == page_id)
                limit = MAX_BUTTONS if scope == "main_button" else MAX_CHIPS if scope == "main_chip" else MAX_PAGE_BUTTONS if scope == "page_button" else MAX_PAGE_TILES
                if count >= limit:
                    errors["base"] = "invalid_script_variable"
                else:
                    instance_id = secrets.token_urlsafe(9)
                    instance = {"id": instance_id, "entity_id": entity_id, "scope": scope,
                                "name": str(user_input.get("name") or "").strip(), "icon": str(user_input.get("icon") or "")}
                    if scope.startswith("page_"):
                        instance["page_id"] = page_id
                    options = dict(self.config_entry.options)
                    options[OPT_SCRIPT_INSTANCES] = [*(options.get(OPT_SCRIPT_INSTANCES) or []), instance]
                    self._script_entity = entity_id
                    self._script_target_key = f"instance:{instance_id}"
                    self._script_new_instance = instance
                    self._script_target = {"key": self._script_target_key, "entity_id": entity_id,
                                           "label": instance["name"] or entity_id}
                    return self.async_show_form(
                        step_id="script_yaml",
                        data_schema=vol.Schema({vol.Required("yaml", default="data: {}\n"): selector.TextSelector(selector.TextSelectorConfig(multiline=True))}),
                        description_placeholders={"script": self._script_target["label"]},
                    )
        scope_options = [
            selector.SelectOptionDict(value="main_button", label="Main screen button"),
            selector.SelectOptionDict(value="main_chip", label="Main screen chip"),
            selector.SelectOptionDict(value="page_button", label="Page button"),
            selector.SelectOptionDict(value="page_tile", label="Page entity or sensor"),
        ]
        fields: dict[Any, Any] = {
            vol.Required("entity_id"): _entities(["script"]),
            vol.Required("scope"): selector.SelectSelector(selector.SelectSelectorConfig(options=scope_options)),
            vol.Optional("name"): str,
            vol.Optional("icon"): selector.SelectSelector(selector.SelectSelectorConfig(options=[
                selector.SelectOptionDict(value="", label="Default"),
                *(selector.SelectOptionDict(value=icon, label=icon) for icon in BUTTON_ICONS),
            ])),
        }
        if self._pages():
            fields[vol.Optional("page_id")] = selector.SelectSelector(selector.SelectSelectorConfig(options=[
                selector.SelectOptionDict(value=str(page["id"]), label=str(page.get("name") or f"Page {index + 1}"))
                for index, page in enumerate(self._pages())
            ]))
        return self.async_show_form(
            step_id="script_add",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_script_yaml(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self._script_entity or not self._script_target_key:
            return await self.async_step_init()
        options = dict(self.config_entry.options)
        data = dict(options.get(OPT_SCRIPT_DATA_INSTANCES) or {})
        current = data.get(self._script_target_key)
        if current is None and not self._script_target_key.startswith("instance:"):
            current = (options.get("script_data") or {}).get(self._script_entity, {})
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                values = self._parse_script_yaml(str(user_input.get("yaml") or "{}"), self._script_entity)
            except (TypeError, ValueError, yaml.YAMLError):
                errors["base"] = "invalid_script_variable"
            else:
                data[self._script_target_key] = values
                options[OPT_SCRIPT_DATA_INSTANCES] = data
                if self._script_new_instance is not None:
                    options[OPT_SCRIPT_INSTANCES] = [*(options.get(OPT_SCRIPT_INSTANCES) or []), self._script_new_instance]
                self._script_entity = None
                self._script_target_key = None
                self._script_target = None
                self._script_new_instance = None
                return self.async_create_entry(data=options)
        default = yaml.safe_dump({"data": current or {}}, sort_keys=False, allow_unicode=True)
        return self.async_show_form(
            step_id="script_yaml",
            data_schema=vol.Schema({vol.Required("yaml", default=default): selector.TextSelector(selector.TextSelectorConfig(multiline=True))}),
            errors=errors,
            description_placeholders={"script": (self._script_target or {}).get("label", self._script_entity)},
        )

    def _reorder_sections(self) -> list[tuple[str, str]]:
        options = self.config_entry.options
        extras = options.get(OPT_SCRIPT_INSTANCES, []) or []
        sections: list[tuple[str, str]] = []
        for scope, option_key, label in (
            ("main_button", OPT_BUTTONS, "Main screen big buttons"),
            ("main_chip", OPT_CHIPS, "Main screen chips"),
        ):
            if options.get(option_key) or any(isinstance(item, dict) and item.get("scope") == scope for item in extras):
                sections.append((scope, label))
        for page_index, page in enumerate(self._pages()):
            page_id = str(page["id"])
            for scope, field, label in (
                ("page_button", "buttons", "buttons"),
                ("page_tile", "tiles", "entities and sensors"),
            ):
                if page.get(field) or any(
                    isinstance(item, dict) and item.get("scope") == scope and str(item.get("page_id")) == page_id
                    for item in extras
                ):
                    sections.append((f"{scope}:{page_id}", f"{page.get('name') or f'Page {page_index + 1}'} · {label}"))
        return sections

    def _reorder_items(self, section: str) -> list[tuple[str, str]]:
        scope, _, page_id = section.partition(":")
        options = self.config_entry.options
        if scope == "main_button":
            entities = list(options.get(OPT_BUTTONS, []) or [])
            names = list(options.get(OPT_BUTTON_NAMES, []) or [])
        elif scope == "main_chip":
            entities = list(options.get(OPT_CHIPS, []) or [])
            names = list(options.get(OPT_CHIP_NAMES, []) or [])
        else:
            page = next((p for p in self._pages() if str(p["id"]) == page_id), {})
            if scope == "page_button":
                entities = list(page.get("buttons", []) or [])
                names = list(page.get("button_names", []) or [])
            else:
                entities = list(page.get("tiles", []) or [])
                names = list(page.get(OPT_PAGE_TILE_NAMES, []) or [])
        occurrences: dict[str, int] = {}
        items: list[tuple[str, str]] = []
        for index, entity_id in enumerate(entities):
            occurrences[entity_id] = occurrences.get(entity_id, 0) + 1
            token = f"entity:{entity_id}:{occurrences[entity_id]}"
            state = self.hass.states.get(entity_id)
            name = names[index] if index < len(names) and names[index] else state.name if state else entity_id
            items.append((token, str(name)))
        for instance in options.get(OPT_SCRIPT_INSTANCES, []) or []:
            if not isinstance(instance, dict) or instance.get("scope") != scope:
                continue
            if scope.startswith("page_") and str(instance.get("page_id")) != page_id:
                continue
            entity_id = str(instance.get("entity_id") or "")
            state = self.hass.states.get(entity_id)
            name = instance.get("name") or (state.name if state else entity_id)
            items.append((f"instance:{instance.get('id', '')}", str(name)))
        order_key = f"{scope}:{page_id}" if page_id else scope
        saved = options.get(OPT_ITEM_ORDER) or {}
        order = saved.get(order_key, []) if isinstance(saved, dict) else []
        if isinstance(order, list):
            rank = {token: index for index, token in enumerate(order)}
            items.sort(key=lambda item: rank.get(item[0], len(rank)))
        return items

    async def async_step_reorder_items(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        sections = self._reorder_sections()
        if user_input is not None:
            self._order_section = str(user_input.get("section") or "")
            if self._order_section not in {key for key, _ in sections}:
                return await self.async_step_init()
            return await self.async_step_reorder_items_edit()
        return self.async_show_form(step_id="reorder_items", data_schema=vol.Schema({
            vol.Required("section"): selector.SelectSelector(selector.SelectSelectorConfig(options=[
                selector.SelectOptionDict(value=key, label=label) for key, label in sections
            ], mode=selector.SelectSelectorMode.LIST)),
        }))

    async def async_step_reorder_items_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._order_section is None:
            return await self.async_step_init()
        items = self._reorder_items(self._order_section)
        if not items:
            return await self.async_step_reorder_items()
        order_key = self._order_section
        if user_input is not None:
            try:
                token = str(user_input["item"])
                position = int(user_input["position"]) - 1
                tokens = [item[0] for item in items]
                if token not in tokens or not 0 <= position < len(tokens):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                return await self.async_step_reorder_items_edit()
            tokens.remove(token)
            tokens.insert(position, token)
            options = dict(self.config_entry.options)
            orders = dict(options.get(OPT_ITEM_ORDER) or {})
            orders[order_key] = tokens
            options[OPT_ITEM_ORDER] = orders
            return self.async_create_entry(data=options)
        fields: dict[Any, Any] = {
            vol.Required("item"): selector.SelectSelector(selector.SelectSelectorConfig(options=[
                selector.SelectOptionDict(value=token, label=f"{index + 1}. {label}")
                for index, (token, label) in enumerate(items)
            ], mode=selector.SelectSelectorMode.LIST)),
            vol.Required("position", default=1): selector.NumberSelector(selector.NumberSelectorConfig(
                min=1, max=len(items), step=1, mode=selector.NumberSelectorMode.BOX
            )),
        }
        return self.async_show_form(step_id="reorder_items_edit", data_schema=vol.Schema(fields))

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
        extra_counts: dict[str, int] = {}
        for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []:
            if isinstance(item, dict) and item.get("scope") in {"main_button", "page_button"}:
                state = self.hass.states.get(item.get("entity_id"))
                default_name = state.name if state else str(item.get("entity_id") or "Script")
                entity_id = str(item.get("entity_id") or "")
                extra_counts[entity_id] = extra_counts.get(entity_id, 0) + 1
                location = "Main" if item["scope"] == "main_button" else "Page button"
                if item.get("page_id"):
                    page = next((p for p in self._pages() if str(p.get("id")) == str(item["page_id"])), {})
                    location = str(page.get("name") or location)
                targets.append(selector.SelectOptionDict(
                    value=f"instance:{item.get('id')}",
                    label=f"{location} · {item.get('name') or default_name} · extra {extra_counts[entity_id]}"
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
                elif parts[0] == "instance" and len(parts) == 2:
                    self._button_target = ("instance", 0, parts[1])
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
        instance = None
        if scope == "instance":
            instances = list(options.get(OPT_SCRIPT_INSTANCES, []) or [])
            instance = next((item for item in instances if isinstance(item, dict) and str(item.get("id")) == str(button_i)), None)
            if instance is None:
                return await self.async_step_button_display()
            state = self.hass.states.get(instance.get("entity_id"))
            button_label = state.name if state else str(instance.get("entity_id"))
            current_name, current_icon = str(instance.get("name") or ""), str(instance.get("icon") or "")
        elif scope == "main":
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
        if scope != "instance":
            entity_id = buttons[button_i] if scope == "main" else pages[page_i]["buttons"][button_i]
            state = self.hass.states.get(entity_id)
            button_label = state.name if state else entity_id
            current_name = names[button_i] if button_i < len(names) else ""
            current_icon = icons[button_i] if button_i < len(icons) else ""
        if user_input is not None:
            if scope == "instance":
                instance["name"] = str(user_input.get("name") or "").strip()
                instance["icon"] = str(user_input.get("icon") or "")
                options[OPT_SCRIPT_INSTANCES] = instances
            else:
                while len(names) <= button_i:
                    names.append("")
                while len(icons) <= button_i:
                    icons.append("")
                names[button_i] = str(user_input.get("name") or "").strip()
                icons[button_i] = str(user_input.get("icon") or "")
            if scope == "main":
                options[OPT_BUTTON_NAMES] = names
                options[OPT_BUTTON_ICONS] = icons
            elif scope == "page":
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
                value = str(user_input["chip"])
                if value.startswith("instance:"):
                    self._tile_target = ("instance", value.split(":", 1)[1])
                else:
                    index = int(value)
                    if not 0 <= index < len(chips):
                        raise ValueError
                    self._tile_target = (-1, index)
            except (KeyError, ValueError):
                return await self.async_step_init()
            return await self.async_step_chip_display_edit()
        targets = []
        for i, entity_id in enumerate(chips):
            state = self.hass.states.get(entity_id)
            names = self.config_entry.options.get(OPT_CHIP_NAMES, []) or []
            label = names[i] if i < len(names) and names[i] else state.name if state else entity_id
            targets.append(selector.SelectOptionDict(value=str(i), label=f"{i + 1}. {label}"))
        extra_counts: dict[str, int] = {}
        for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []:
            if isinstance(item, dict) and item.get("scope") == "main_chip":
                state = self.hass.states.get(item.get("entity_id"))
                label = item.get("name") or (state.name if state else item.get("entity_id"))
                entity_id = str(item.get("entity_id") or "")
                extra_counts[entity_id] = extra_counts.get(entity_id, 0) + 1
                targets.append(selector.SelectOptionDict(value=f"instance:{item.get('id')}", label=f"Main chip · {label} · extra {extra_counts[entity_id]}"))
        return self.async_show_form(step_id="chip_display", data_schema=vol.Schema({
            vol.Required("chip"): selector.SelectSelector(selector.SelectSelectorConfig(options=targets, mode=selector.SelectSelectorMode.LIST)),
        }))

    async def async_step_chip_display_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._tile_target is None:
            return await self.async_step_init()
        options = dict(self.config_entry.options)
        if self._tile_target[0] == "instance":
            instances = list(options.get(OPT_SCRIPT_INSTANCES, []) or [])
            instance = next((item for item in instances if isinstance(item, dict) and str(item.get("id")) == str(self._tile_target[1])), None)
            if instance is None:
                return await self.async_step_chip_display()
            state = self.hass.states.get(instance.get("entity_id"))
            label = state.name if state else str(instance.get("entity_id"))
            current_name, current_icon = str(instance.get("name") or ""), str(instance.get("icon") or "")
            if user_input is not None:
                instance["name"] = str(user_input.get("name") or "").strip()
                instance["icon"] = str(user_input.get("icon") or "")
                options[OPT_SCRIPT_INSTANCES] = instances
                self._tile_target = None
                return self.async_create_entry(data=options)
        else:
            index = int(self._tile_target[1])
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
        extra_counts: dict[str, int] = {}
        for item in self.config_entry.options.get(OPT_SCRIPT_INSTANCES, []) or []:
            if isinstance(item, dict) and item.get("scope") == "page_tile":
                state = self.hass.states.get(item.get("entity_id"))
                page = next((p for p in self._pages() if str(p.get("id")) == str(item.get("page_id"))), {})
                label = item.get("name") or (state.name if state else item.get("entity_id"))
                entity_id = str(item.get("entity_id") or "")
                extra_counts[entity_id] = extra_counts.get(entity_id, 0) + 1
                targets.append(selector.SelectOptionDict(value=f"instance:{item.get('id')}", label=f"{page.get('name') or 'Page'} · {label} · extra {extra_counts[entity_id]}"))
        return targets

    async def async_step_tile_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        targets = self._tile_targets()
        if user_input is not None:
            try:
                value = str(user_input["tile"])
                if value.startswith("instance:"):
                    self._tile_target = ("instance", value.split(":", 1)[1])
                else:
                    page_i, tile_i = (int(part) for part in value.split(":"))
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
        if self._tile_target[0] == "instance":
            options = dict(self.config_entry.options)
            instances = list(options.get(OPT_SCRIPT_INSTANCES, []) or [])
            instance = next((item for item in instances if isinstance(item, dict) and str(item.get("id")) == str(self._tile_target[1])), None)
            if instance is None:
                return await self.async_step_tile_display()
            state = self.hass.states.get(instance.get("entity_id"))
            label = state.name if state else str(instance.get("entity_id"))
            current_name, current_icon = str(instance.get("name") or ""), str(instance.get("icon") or "")
            if user_input is not None:
                instance["name"] = str(user_input.get("name") or "").strip()
                instance["icon"] = str(user_input.get("icon") or "")
                options[OPT_SCRIPT_INSTANCES] = instances
                self._tile_target = None
                return self.async_create_entry(data=options)
            icon_options = [selector.SelectOptionDict(value="", label="Default")]
            icon_options.extend(selector.SelectOptionDict(value=icon, label=icon) for icon in BUTTON_ICONS)
            return self.async_show_form(step_id="tile_display_edit", data_schema=vol.Schema({
                vol.Optional("name", default=current_name): str,
                vol.Optional("icon", default=current_icon): selector.SelectSelector(selector.SelectSelectorConfig(options=icon_options)),
            }), description_placeholders={"tile": label})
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
                instances = imported.get(OPT_SCRIPT_INSTANCES, [])
                if not isinstance(instances, list) or any(
                    not isinstance(item, dict)
                    or not isinstance(item.get("id"), str)
                    or not isinstance(item.get("entity_id"), str)
                    or not item["entity_id"].startswith("script.")
                    or item.get("scope") not in {"main_button", "main_chip", "page_button", "page_tile"}
                    for item in instances
                ):
                    raise ValueError
                script_values = imported.get(OPT_SCRIPT_DATA_INSTANCES, {})
                if not isinstance(script_values, dict) or any(not isinstance(value, dict) for value in script_values.values()):
                    raise ValueError
                item_orders = imported.get(OPT_ITEM_ORDER, {})
                if not isinstance(item_orders, dict) or any(
                    not isinstance(key, str) or not isinstance(order, list)
                    or any(not isinstance(token, str) for token in order)
                    for key, order in item_orders.items()
                ):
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
                        "id": str(cur.get("id") or secrets.token_urlsafe(9)),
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
        content_keys = (
            OPT_WEATHER, OPT_WEATHER_HOURLY, OPT_CALENDARS, OPT_CAMERAS, OPT_ENERGY_DASHBOARD,
            OPT_CHIPS, OPT_BUTTONS, OPT_BUTTONS_WHEN,
        )
        options = self.config_entry.options
        if user_input is not None:
            if len(user_input.get(OPT_CHIPS, [])) > MAX_CHIPS:
                errors[OPT_CHIPS] = "too_many_chips"
            elif len(user_input.get(OPT_BUTTONS, [])) > MAX_BUTTONS:
                errors[OPT_BUTTONS] = "too_many_buttons"
            else:
                try:
                    button_names = _parse_button_overrides(options.get(OPT_BUTTON_NAMES, []), len(user_input.get(OPT_BUTTONS, [])))
                    button_icons = _parse_button_overrides(
                        options.get(OPT_BUTTON_ICONS, []), len(user_input.get(OPT_BUTTONS, [])), icons=True
                    )
                    chip_names = _parse_button_overrides(options.get(OPT_CHIP_NAMES, []), len(user_input.get(OPT_CHIPS, [])))
                    chip_icons = _parse_button_overrides(
                        options.get(OPT_CHIP_ICONS, []), len(user_input.get(OPT_CHIPS, [])), icons=True
                    )
                except (ValueError, json.JSONDecodeError):
                    errors["base"] = "invalid_layout_or_script_data"
                else:
                    data = dict(options)
                    for key in content_keys:
                        data.pop(key, None)
                    data.update(user_input)
                    data.update({
                        "script_data": options.get("script_data", {}),
                        OPT_SCRIPT_INSTANCES: options.get(OPT_SCRIPT_INSTANCES, []),
                        OPT_SCRIPT_DATA_INSTANCES: options.get(OPT_SCRIPT_DATA_INSTANCES, {}),
                        OPT_ITEM_ORDER: options.get(OPT_ITEM_ORDER, {}),
                        OPT_BUTTON_NAMES: button_names,
                        OPT_BUTTON_ICONS: button_icons,
                        OPT_CHIP_NAMES: chip_names,
                        OPT_CHIP_ICONS: chip_icons,
                        OPT_PAGES: self._pages(),
                    })
                    return self.async_create_entry(data=data)

        def opt(key: str, default: Any = None) -> dict[str, Any]:
            value = options.get(key, default)
            return {"suggested_value": value} if value not in (None, "", []) else {}

        schema = vol.Schema({
            vol.Optional(OPT_WEATHER, description=opt(OPT_WEATHER)): _entities(["weather"]),
            vol.Optional(OPT_WEATHER_HOURLY, description=opt(OPT_WEATHER_HOURLY)): _entities(["weather"]),
            vol.Optional(OPT_CALENDARS, description=opt(OPT_CALENDARS)): _entities(["calendar"], True),
            vol.Optional(OPT_CAMERAS, description=opt(OPT_CAMERAS)): _entities(["camera"], True),
            vol.Required(OPT_ENERGY_DASHBOARD, default=options.get(OPT_ENERGY_DASHBOARD, False)): bool,
            vol.Optional(OPT_CHIPS, description=opt(OPT_CHIPS)): _entities(None, True),
            vol.Optional(OPT_BUTTONS, description=opt(OPT_BUTTONS)): _entities(None, True),
            vol.Optional(OPT_BUTTONS_WHEN, description=opt(OPT_BUTTONS_WHEN)): _entities(
                ["input_boolean", "binary_sensor", "switch"]
            ),
        })
        return self.async_show_form(step_id="main", data_schema=schema, errors=errors)

    async def async_step_general(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        options = self.config_entry.options
        if user_input is not None:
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
                    general_keys = (
                        OPT_CALL, OPT_CLOCK_24, OPT_OPEN_ENTRANCES, OPT_BROADCAST_URL, OPT_SCREEN_MODE,
                        OPT_DASHBOARD_PATH, OPT_RETURN_MIN, OPT_RESTART_ENABLED, OPT_AUTO_MEMORY_TRIM,
                        OPT_RESTART_TIME, OPT_WIDTH, OPT_HEIGHT,
                    )
                    data = dict(options)
                    for key in general_keys:
                        data.pop(key, None)
                    data.update(user_input)
                    data[OPT_BROADCAST_URL] = broadcast_url
                    data[OPT_DASHBOARD_PATH] = dashboard_path
                    return self.async_create_entry(data=data)

        existing_broadcast_url = options.get(OPT_BROADCAST_URL)
        if existing_broadcast_url is None:
            try:
                parsed = urlsplit(self.config_entry.data.get(CONF_HA_URL, ""))
                existing_broadcast_url = self.config_entry.data.get(CONF_HA_URL, "") if parsed.scheme == "https" else ""
            except ValueError:
                existing_broadcast_url = ""

        def opt(key: str, default: Any = None) -> dict[str, Any]:
            value = options.get(key, default)
            return {"suggested_value": value} if value not in (None, "", []) else {}

        schema = vol.Schema({
            vol.Optional(OPT_CALL, description=opt(OPT_CALL)): _entities(),
            vol.Required(OPT_CLOCK_24, default=options.get(OPT_CLOCK_24, False)): bool,
            vol.Required(OPT_OPEN_ENTRANCES, default=options.get(OPT_OPEN_ENTRANCES, False)): bool,
            vol.Optional(OPT_BROADCAST_URL, default=existing_broadcast_url): str,
            vol.Required(OPT_SCREEN_MODE, default=options.get(OPT_SCREEN_MODE, DEFAULT_SCREEN_MODE)): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["arcane", "home_assistant"], translation_key="screen_mode")
            ),
            vol.Optional(OPT_DASHBOARD_PATH, default=options.get(OPT_DASHBOARD_PATH, DEFAULT_DASHBOARD_PATH)): str,
            vol.Required(OPT_RETURN_MIN, default=options.get(OPT_RETURN_MIN, DEFAULT_RETURN_MIN)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=240)
            ),
            vol.Required(OPT_RESTART_ENABLED, default=options.get(OPT_RESTART_ENABLED, DEFAULT_RESTART_ENABLED)): bool,
            vol.Required(OPT_AUTO_MEMORY_TRIM, default=options.get(OPT_AUTO_MEMORY_TRIM, DEFAULT_AUTO_MEMORY_TRIM)): bool,
            vol.Required(OPT_RESTART_TIME, default=options.get(OPT_RESTART_TIME, DEFAULT_RESTART_TIME)): selector.TimeSelector(),
            vol.Required(OPT_WIDTH, default=options.get(OPT_WIDTH, DEFAULT_WIDTH)): vol.Coerce(int),
            vol.Required(OPT_HEIGHT, default=options.get(OPT_HEIGHT, DEFAULT_HEIGHT)): vol.Coerce(int),
        })
        return self.async_show_form(step_id="general", data_schema=schema, errors=errors)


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
