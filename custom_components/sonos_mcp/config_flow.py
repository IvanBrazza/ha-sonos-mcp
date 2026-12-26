"""Connect the official Sonos MCP server through HA's native OAuth flow."""

import json
import logging
from typing import Any, override

import voluptuous as vol

from homeassistant.components.mcp.config_flow import validate_input
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_CLIENT_ID, CONF_TOKEN, CONF_URL
from homeassistant.helpers import selector
from homeassistant.helpers.config_entry_oauth2_flow import AbstractOAuth2FlowHandler

from .const import CONF_ALLOWED_TOOLS
from .oauth import DOMAIN, MCP_URL, SonosOAuth, register_client

_LOGGER = logging.getLogger(__name__)


class SonosMcpConfigFlow(AbstractOAuth2FlowHandler, domain=DOMAIN):
    """A fixed-endpoint OAuth public client; no manual credentials or proxy."""

    DOMAIN = DOMAIN
    VERSION = 1
    logger = _LOGGER

    def __init__(self) -> None:
        super().__init__()
        self.client_id: str | None = None

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(MCP_URL)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            try:
                self.client_id = await register_client(self.hass)
            except Exception as error:
                # Do not log response bodies, credentials or OAuth URLs.
                _LOGGER.warning("Sonos client registration failed: %s", type(error).__name__)
                errors["base"] = "cannot_register"
            else:
                self.flow_impl = SonosOAuth(self.hass, self.client_id)
                return await self.async_step_auth()
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({}), errors=errors
        )

    @override
    async def async_oauth_create_entry(self, data: dict) -> ConfigFlowResult:
        async def token_manager() -> str:
            return data[CONF_TOKEN][CONF_ACCESS_TOKEN]

        try:
            await validate_input(self.hass, {CONF_URL: MCP_URL}, token_manager)
        except Exception as error:
            _LOGGER.warning("Sonos MCP connection failed: %s", type(error).__name__)
            return self.async_abort(reason="cannot_connect")
        entry_data = {CONF_URL: MCP_URL, CONF_CLIENT_ID: self.client_id, **data}
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data=entry_data
            )
        return self.async_create_entry(title="Sonos MCP", data=entry_data)

    async def async_step_reauth(self, entry_data: dict) -> ConfigFlowResult:
        # Native MCP may pass only an auth_header after a 401. The persisted
        # entry is authoritative for this installation's registered client.
        self.client_id = self._get_reauth_entry().data[CONF_CLIENT_ID]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm", data_schema=vol.Schema({})
            )
        self.flow_impl = SonosOAuth(self.hass, self.client_id)
        return await self.async_step_auth()

    @staticmethod
    @override
    def async_get_options_flow(config_entry):
        """Expose the tool allowlist as a reconfigure option."""
        return SonosMcpOptionsFlow(config_entry)


def _current_allowed(entry) -> set[str]:
    """Normalise the stored allowlist (list or legacy multi-line string)."""
    raw = entry.options.get(CONF_ALLOWED_TOOLS) or ""
    if isinstance(raw, list):
        return {str(name).strip() for name in raw if str(name).strip()}
    return {name.strip() for name in raw.splitlines() if name.strip()}


def _safe_description(text: str | None) -> str | None:
    """Descriptions are str.format-ed with placeholders; brace-escape tool text."""
    if not text or not text.strip():
        return None
    return text.strip().replace("{", "{{").replace("}", "}}")


def _estimate_schema_tokens(tool) -> int:
    """Rough prompt cost of this tool (name + description + JSON schema).

    Agents send each tool as JSON; ~4 characters per token is a good rule of
    thumb for JSON schemas. Good enough to compare tools, not exact.
    """
    payload = json.dumps(
        {
            "name": tool.name,
            "description": getattr(tool, "description", None) or "",
            "parameters": getattr(tool, "inputSchema", None) or {},
        },
        ensure_ascii=False,
    )
    return max(1, round(len(payload) / 4))


def _field_description(tool) -> str:
    """Server description plus the approximate prompt cost of the tool."""
    parts = []
    text = _safe_description(tool.description)
    if text:
        parts.append(text)
    parts.append(f"Adds roughly {_estimate_schema_tokens(tool)} tokens to the agent prompt")
    return " — ".join(parts)


class SonosMcpOptionsFlow(OptionsFlowWithReload):
    """Pick exposed tools with one toggle per available tool.

    Each tool the server offers gets a boolean field labelled with its name
    and described with the tool's own description. Saving stores the selected
    names under allowed_tools; an empty selection means all tools (upstream
    behaviour). Changes apply when the entry reloads, which HA does
    automatically after the options flow finishes.
    """

    def __init__(self, config_entry) -> None:
        self._config_entry = config_entry

    @override
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        from . import get_all_tools

        tools = get_all_tools(self._config_entry)
        if not tools:
            return self.async_show_form(
                step_id="init",
                data_schema=vol.Schema({}),
                errors={"base": "no_tools"},
            )
        if user_input is not None:
            selected = [name for name, enabled in user_input.items() if enabled]
            return self.async_create_entry(
                data={CONF_ALLOWED_TOOLS: selected}
            )

        allowed = _current_allowed(self._config_entry)
        fields: dict[Any, Any] = {}
        for tool in tools:
            fields[
                vol.Optional(
                    tool.name,
                    default=(not allowed) or (tool.name in allowed),
                    description=_field_description(tool),
                )
            ] = selector.BooleanSelector()
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(fields)
        )
