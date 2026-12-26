"""Expose Sonos MCP tools using Home Assistant's existing MCP implementation.

Fork additions (IvanBrazza):
- Optional tool allowlist, configurable per-entry via the options flow.
  Tools not in the allowlist are dropped from the tool list so they
  never reach the conversation agent's prompt. Empty allowlist = all
  tools (upstream behaviour).
"""

import logging

from homeassistant.components.mcp import ModelContextProtocolAPI
from homeassistant.components.mcp.coordinator import ModelContextProtocolCoordinator
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_CLIENT_ID, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import CONF_ALLOWED_TOOLS
from .oauth import DOMAIN, SonosOAuth

_LOGGER = logging.getLogger(__name__)

type SonosMcpConfigEntry = ConfigEntry[ModelContextProtocolCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: SonosMcpConfigEntry) -> bool:
    """Load the tool list without playing music or changing any speakers."""
    implementation = SonosOAuth(hass, entry.data[CONF_CLIENT_ID])
    session = OAuth2Session(hass, entry, implementation)

    async def token_manager() -> str:
        await session.async_ensure_token_valid()
        return session.token[CONF_ACCESS_TOKEN]

    coordinator = ModelContextProtocolCoordinator(hass, entry, token_manager)
    await coordinator.async_config_entry_first_refresh()

    allowed = [
        name.strip()
        for name in (entry.options.get(CONF_ALLOWED_TOOLS) or "").splitlines()
        if name.strip()
    ]
    if allowed:
        all_tools = coordinator.data or []
        kept = [tool for tool in all_tools if tool.name in allowed]
        dropped = sorted({tool.name for tool in all_tools} - {tool.name for tool in kept})
        coordinator.async_set_updated_data(kept)
        _LOGGER.info(
            "Sonos MCP: allowed %d of %d tools; filtered out: %s",
            len(kept),
            len(all_tools),
            ", ".join(dropped),
        )
        missing = sorted(set(allowed) - {tool.name for tool in kept})
        if missing:
            _LOGGER.warning(
                "Sonos MCP: allowlist entries not offered by the server: %s",
                ", ".join(missing),
            )

    unsubscribe = llm.async_register_api(
        hass,
        ModelContextProtocolAPI(
            hass=hass,
            id=f"{DOMAIN}-{entry.entry_id}",
            name=entry.title,
            coordinator=coordinator,
        ),
    )
    entry.async_on_unload(unsubscribe)
    entry.runtime_data = coordinator
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SonosMcpConfigEntry) -> bool:
    """HA owns the OAuth session and coordinator lifetime."""
    return True
