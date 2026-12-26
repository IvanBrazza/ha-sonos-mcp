# Changelog
## 0.2.5 (fork)

Re-measured the README tool reference with a real BPE tokenizer against the actual
tools[] payload sent to the LLM (full JSON schemas included). The earlier
chars/4 estimates silently omitted the parameter schemas and undercounted by
roughly 2x; all-34-tools is now shown at ~6,100 tokens, matching measured
prompt overhead. Documentation only.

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
