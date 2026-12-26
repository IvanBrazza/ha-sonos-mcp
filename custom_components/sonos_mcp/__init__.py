"""Expose Sonos MCP tools using Home Assistant's MCP implementation."""

from homeassistant.components.mcp import ModelContextProtocolAPI
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_CLIENT_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import CONF_ALLOWED_TOOLS, CONF_SERVER_NAME
from .coordinator import SonosMcpConfigEntry, SonosMcpCoordinator, allowed_tools
from .oauth import DOMAIN, SonosOAuth


async def async_migrate_entry(hass: HomeAssistant, entry: SonosMcpConfigEntry) -> bool:
    """Preserve unrestricted access for entries with a legacy empty allowlist."""
    if entry.version == 1:
        options = dict(entry.options)
        raw = options.get(CONF_ALLOWED_TOOLS)
        valid_legacy_format = isinstance(raw, str) or (
            isinstance(raw, list) and all(isinstance(name, str) for name in raw)
        )
        if valid_legacy_format and not allowed_tools(options):
            options.pop(CONF_ALLOWED_TOOLS)
        hass.config_entries.async_update_entry(entry, options=options, version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SonosMcpConfigEntry) -> bool:
    """Load the tool list without playing music or changing any speakers."""
    implementation = SonosOAuth(hass, entry.data[CONF_CLIENT_ID])
    session = OAuth2Session(hass, entry, implementation)

    async def token_manager() -> str:
        await session.async_ensure_token_valid()
        return session.token[CONF_ACCESS_TOKEN]

    coordinator = SonosMcpCoordinator(hass, entry, token_manager)
    await coordinator.async_config_entry_first_refresh()

    # HA versions with MCP tool namespacing retain the initialization response.
    # Their native API uses the persisted server name to build tool prefixes.
    if (server_info := getattr(coordinator, "server_info", None)) is not None:
        server_name = server_info.server_info.name
        if entry.data.get(CONF_SERVER_NAME) != server_name:
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_SERVER_NAME: server_name}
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
    """Allow HA to run the entry's unload callbacks."""
    return True
