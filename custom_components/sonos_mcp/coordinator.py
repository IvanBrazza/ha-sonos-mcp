"""Discover and filter Sonos tools through Home Assistant's MCP coordinator."""

from collections.abc import Mapping
from typing import override

from homeassistant.components.mcp.coordinator import (
    ModelContextProtocolCoordinator,
    TokenManager,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.llm import Tool

from .const import CONF_ALLOWED_TOOLS

type SonosMcpConfigEntry = ConfigEntry[SonosMcpCoordinator]


def allowed_tools(options: Mapping[str, object]) -> set[str] | None:
    """Return the configured names, or None when every tool is permitted."""
    if CONF_ALLOWED_TOOLS not in options:
        return None

    raw = options[CONF_ALLOWED_TOOLS]
    if isinstance(raw, str):
        raw = raw.splitlines()
    if isinstance(raw, list):
        return {name.strip() for name in raw if isinstance(name, str) and name.strip()}
    return set()


class SonosMcpCoordinator(ModelContextProtocolCoordinator):
    """Keep the discovered catalogue and expose only the selected tools."""

    def __init__(
        self, hass: HomeAssistant, entry: SonosMcpConfigEntry, token_manager: TokenManager
    ) -> None:
        super().__init__(hass, entry, token_manager)
        self.all_tools: list[Tool] = []

    @override
    async def _async_update_data(self) -> list[Tool]:
        """Filter each successful discovery, including the initial refresh."""
        self.all_tools = await super()._async_update_data()
        allowed = allowed_tools(self.config_entry.options)
        if allowed is None:
            return self.all_tools
        return [tool for tool in self.all_tools if tool.name in allowed]
