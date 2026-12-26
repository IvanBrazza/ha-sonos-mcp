# Changelog
## 0.2.6 (fork)

- Filter the Sonos tool catalogue after every successful discovery. The
  options form continues to show disabled tools.
- Turning every tool off now exposes no Sonos tools. Existing empty
  allowlists are migrated to preserve unrestricted access.
- Verify native MCP tool namespacing, options reload and OAuth compatibility
  on Home Assistant 2026.9.4 and 2026.12.2.
- Clarify the README token estimates and add a local measurement script.

## 0.2.5 (fork)

Updated the README tool estimates using a BPE tokenizer and including full
parameter schemas in the measured tool definitions.

## 0.2.4 (fork)

- Options page is back to plain toggles; the tool catalogue moved
  to a Tool reference table in the README (descriptions +
  approximate token costs measured from the live server).
## 0.2.3 (fork)

- Fix: descriptions and token estimates were passed via schema field
  metadata, which the config-flow UI ignores. The catalogue (tool,
  description, approximate token cost) now renders in the step
  description above the toggles.

## 0.2.2 (fork)

- Options flow toggles now show the approximate token cost of each tool
  (name + description + JSON schema) next to the server's description, so
  you can weigh what each exposed tool adds to the agent prompt.


## 0.2.1 (fork)

- Options flow now shows one toggle per tool offered by the Sonos MCP
  server, described with the tool's own description, instead of a
  multi-line text field. Legacy multi-line allowlists still load and
  are migrated to the list format on the next save.


## 0.2.0 (fork)

- Add an optional tool allowlist, editable via the integration's options
  flow (Configure) without re-authenticating. One tool name per line;
  empty means all tools (upstream behaviour). Filtered tools are dropped
  from the list exposed to conversation agents, shrinking LLM prompts.
- Backport the HA core server_name persistence fix from
  components/mcp/__init__.py (required on HA 2026.12.x).


## 0.1.1

- Fix reauthorization after an MCP HTTP 401: read the OAuth client ID from
  the existing config entry instead of the reauth payload, which may only
  contain `auth_header`.
- Verify expired-token refresh, concurrent refresh serialization, rotated
  refresh-token persistence and reuse after reload against HA 2026.9.4.
- Extract the integration into a standalone Git project with reproducible
  build and test commands. No credentials or NAS configuration are included.

## 0.1.0

- Connect to the official Sonos MCP endpoint using dynamic public-client
  registration and PKCE through Home Assistant's native OAuth helpers.
- Expose Sonos tools through Home Assistant's existing MCP/LLM integration.
