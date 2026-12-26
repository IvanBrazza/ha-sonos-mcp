"""Expose Sonos MCP tools using Home Assistant's existing MCP implementation.

Fork additions (IvanBrazza):
- Optional tool allowlist, configurable per-entry via the options flow.
  Tools not in the allowlist are dropped from the tool list so they
  never reach the conversation agent's prompt. Empty allowlist = all
  tools (upstream behaviour).
- Backport of the HA core server_name persistence fix (components/mcp
  __init__.py): this component sets up the coordinator itself, so it must
  persist server_name on the config entry like core does for native entries.

"""

import logging

from homeassistant.components.mcp import ModelContextProtocolAPI
from homeassistant.components.mcp.coordinator import ModelContextProtocolCoordinator
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_CLIENT_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import CONF_ALLOWED_TOOLS, CONF_SERVER_NAME
from .oauth import DOMAIN, SonosOAuth

_LOGGER = logging.getLogger(__name__)

type SonosMcpConfigEntry = ConfigEntry[ModelContextProtocolCoordinator]

# The coordinator's data is filtered in place, so the unfiltered tool list is
# kept here (keyed by entry id) to let the options flow show every tool.
_ALL_TOOLS: dict[str, list] = {}


def get_all_tools(entry: ConfigEntry) -> list:
    """Full tool list before allowlist filtering."""
    stored = _ALL_TOOLS.get(entry.entry_id)
    if stored:
        return stored
    coordinator = getattr(entry, "runtime_data", None)
    return list(getattr(coordinator, "data", None) or [])



async def async_setup_entry(hass: HomeAssistant, entry: SonosMcpConfigEntry) -> bool:
    """Load the tool list without playing music or changing any speakers."""
    implementation = SonosOAuth(hass, entry.data[CONF_CLIENT_ID])
    session = OAuth2Session(hass, entry, implementation)

    async def token_manager() -> str:
        await session.async_ensure_token_valid()
        return session.token[CONF_ACCESS_TOKEN]

    coordinator = ModelContextProtocolCoordinator(hass, entry, token_manager)
    await coordinator.async_config_entry_first_refresh()

    _ALL_TOOLS[entry.entry_id] = list(coordinator.data or [])


    # Backport of the HA core fix in components/mcp/__init__.py: persist the
    # upstream server name so tool naming is stable. Core only applies this to
    # entries set up by its own mcp integration; this custom component sets up
    # the coordinator itself, so the fix must live here too.
    assert coordinator.server_info is not None
    server_name = coordinator.server_info.server_info.name
    if entry.data.get(CONF_SERVER_NAME) != server_name:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_SERVER_NAME: server_name}
        )

    raw_allowed = entry.options.get(CONF_ALLOWED_TOOLS) or ""
    if isinstance(raw_allowed, list):
        allowed = [str(name).strip() for name in raw_allowed if str(name).strip()]
    else:
        allowed = [
            name.strip() for name in raw_allowed.splitlines() if name.strip()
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
    _ALL_TOOLS.pop(entry.entry_id, None)
    return True
