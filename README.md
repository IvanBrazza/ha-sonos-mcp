# Sonos MCP for Home Assistant

Custom integration for the official `https://mcp.ws.sonos.com/mcp` server.
It exposes Sonos tools to Home Assistant conversation agents such as Ollama.
It is independent of speech-to-text/text-to-speech providers and does not
replace the regular Sonos integration.

## Why this integration exists

Home Assistant Core 2026.9.4's native MCP setup does not implement the Sonos
dynamic OAuth public-client registration/PKCE setup flow. This integration
adds that flow and reuses Home Assistant's OAuth callback, CSRF protection,
PKCE S256, token persistence, refresh serialization, MCP transport, tool
validation and LLM API.

It does not patch Home Assistant, run a proxy, expose a new endpoint, or
require a client secret. Sonos authorization is performed in the browser.

## Compatibility

- Requires Home Assistant Core **2026.9.4** or later. Local tests cover **2026.9.4** and **2026.12.2** on Python **3.14**.
- Uses internal native HA MCP classes. Recheck compatibility before upgrading HA.
- This is a custom integration, not an official Sonos or Home Assistant release.

## Install

### Via HACS (recommended)

1. HACS → ⋮ → Custom repositories, add `https://github.com/IvanBrazza/ha-sonos-mcp`
   with category **Integration**.
2. Search for **Sonos MCP** in HACS and install it.
3. Restart Home Assistant when prompted.
4. Add **Sonos MCP** under **Settings → Devices & services**.
5. Sign in to Sonos in the browser and review the consent screen.
6. Select the **Sonos MCP** tool API in the desired conversation agent's options.

Updates arrive in HACS as new releases (the tag matches the manifest version).
Keep the existing config entry when updating; it contains the registered
client ID and OAuth tokens.

### Manual

1. Copy `custom_components/sonos_mcp/` into the HA configuration directory's
   `custom_components/` folder. Alternatively, extract the build ZIP into
   the HA configuration directory.
2. Restart Home Assistant.
3. Add **Sonos MCP** under **Settings → Devices & services**.

4. Sign in to Sonos in the browser and review the consent screen.
5. Select the **Sonos MCP** tool API in the desired conversation agent's options.

Setup only initializes MCP and reads the tool list. Subsequent commands can
control playback through the selected agent and authorized Sonos tools.

For an update, replace only the integration's files and restart HA. Keep the
existing config entry; it contains the registered client ID and OAuth tokens.

## Tool allowlist

Open **Settings → Devices & services → Sonos MCP → Configure** to choose
which tools to expose to conversation agents. Before a selection is saved,
all discovered tools are exposed. After saving, only the enabled tools are
exposed. Turn every toggle off to expose zero Sonos tools. Saving reloads
the entry automatically.

On upgrade, an empty allowlist from an older fork release is cleared so
the entry continues to expose all tools. Non-empty legacy multiline
allowlists are still supported and are stored as a list on the next save.
The upgrade moves entries to version 2. To roll back to an older integration
release, restore a Home Assistant backup taken before the migration.

## Tool reference

These historical estimates come from the fork's v0.2.5 measurement of
individual provider-formatted `tools` entries using tiktoken's
`cl100k_base` encoding. Each entry included the function name, description,
and full parameter schema. The original payload is unavailable for
reproducing those exact figures. Counts vary with the schema, provider
format, serialization, and model tokenizer.

### Discovery

| Tool | ~Tokens | What it does |
| --- | --- | --- |
| get_households_and_groups_and_players | 235 | Households, groups (with playback state) and players with capabilities/models. Call it first, and again after any grouping change — group IDs go stale. |
| get_registered_music_services | 129 | Music services set up on the household. |

### Playback control

| Tool | ~Tokens | What it does |
| --- | --- | --- |
| resume | 123 | Unpause / continue playback on a group. |
| pause | 112 | Pause playback on a group. |
| skip_to_next_track | 86 | Skip to the next track. |
| skip_to_previous_track | 87 | Skip to the previous track. |
| seek | 182 | Jump to an absolute time or +/-delta within the current track. |
| get_now_playing | 150 | What is playing: source, track/artist/album/duration, next track. Call it every time the user asks. |
| get_shuffle_repeat_crossfade | 93 | Shuffle, repeat and crossfade settings for a group. |
| set_shuffle_repeat_crossfade | 209 | Change shuffle/repeat/repeat_one/crossfade; applies from the next track. |
| get_night_sound_and_speech_enhancement | 144 | Night Sound / Speech Enhancement state (soundbars only). |
| set_night_sound_and_speech_enhancement | 195 | Set Night Sound / Speech Enhancement (soundbars only). |

### Starting content

| Tool | ~Tokens | What it does |
| --- | --- | --- |
| play_track | 179 | Play a specific track. |
| play_album | 205 | Play an album. |
| play_artist | 191 | Play an artist mix. |
| play_playlist | 259 | Play a music-service playlist. |
| play_radio | 443 | Play a named live radio station or hosted show. |
| play_station | 398 | Play an endless station generated from a seed (artist/track/name). |
| play_sonos_playlist | 169 | Play a Sonos-app playlist (ID from get_sonos_playlists). |
| play_sonos_favorite | 160 | Play a Sonos favorite (ID from get_sonos_favorites). |
| play_player_line_in | 200 | Play a player line-in source (turntable etc.) on a group. |
| get_sonos_favorites | 153 | List Sonos favorites (name + ID). |
| get_sonos_playlists | 135 | List Sonos playlists (name, ID, track count). |

### Volume

| Tool | ~Tokens | What it does |
| --- | --- | --- |
| get_player_volume | 101 | Volume and mute state of a single player. |
| set_player_volume | 137 | Set player volume (does not change mute). |
| adjust_player_volume | 144 | Turn player volume up/down by a delta. |
| set_player_mute | 121 | Mute/unmute a single player. |
| get_group_volume | 113 | Volume and mute state of a group (average of its players). |
| set_group_volume | 185 | Set group volume; scales players proportionally, unmutes if muted. |
| adjust_group_volume | 191 | Turn group volume up/down proportionally; unmutes if muted. |
| set_group_mute | 122 | Mute/unmute all players in a group. |

### Grouping

| Tool | ~Tokens | What it does |
| --- | --- | --- |
| add_players_to_group | 255 | Add players to a group (they adopt its audio). Re-call discovery afterwards. |
| remove_players_from_group | 216 | Remove players (they stop; the rest continues). Re-call discovery afterwards. |
| move_audio_to_players | 296 | Move current audio to a new set of players, atomically. Re-call discovery afterwards. |

The 34 entries add up to **6,118 tokens**. A nine-tool voice set
(`get_households_and_groups_and_players`, `resume`, `pause`,
`skip_to_next_track`, `skip_to_previous_track`, `get_now_playing`,
`play_track`, `play_playlist`, and `play_station`) adds up to **1,629 tokens**,
about **73% fewer tokens** in the tool definitions. These sums exclude array
framing, any separate tool-name list in the system prompt, and provider
prompt formatting. Fewer tool definitions reduce prompt input. Response
latency depends on the model, provider, and prompt cache behavior.

To measure another catalogue, save the provider-formatted `tools` array
locally as JSON and run:

```sh
uv run scripts/measure-tool-tokens.py tools.json
uv run scripts/measure-tool-tokens.py tools.json --tool sonos-remote__get_now_playing
```

Use the exact names in your input for `--tool`, including any namespace.
The script counts each definition and the compact JSON array. It works
from local input and requires no Sonos or Home Assistant credentials. The
first run may download the tokenizer data.

## OAuth refresh and troubleshooting

Before each MCP connection, HA checks `expires_at` with a 20-second safety
margin. Expired access tokens are refreshed using the registered public
client ID and refresh token. HA persists the new token, including a rotated
refresh token, and serializes concurrent refresh attempts. No periodic
background token-refresh job is required.

A revoked refresh token or other non-recoverable token error requires a new
Sonos login. Transient outages do not by themselves mean credentials expired.

For an outage, check **Settings → Devices & services → Sonos MCP** and HA's
logs. Record the exact time, integration state, exception type and whether
the same read-only command works after retrying. A regular Sonos speaker
entity being unavailable is distinct from the Sonos MCP integration state.
Do not publish tokens, config-entry exports or authorization URLs.

## Development

Prerequisites: Node.js 22+, [`uv`](https://docs.astral.sh/uv/) and `zip`.
The Node runner asks uv for Python 3.14 and pinned HA/MCP dependencies in
an isolated environment. No npm dependencies are required.

```sh
npm test
npm test -- 2026.9.4
npm run build
```

- `verify.mjs` exercises real HA setup, migration, options reload and MCP API
  behavior using synthetic credentials and a simulated Sonos server. The
  default run uses HA 2026.12.2 with MCP 2.3.0. The baseline run uses HA
  2026.9.4 with MCP 1.26.0. Run the baseline on Linux if its Python process
  crashes during shutdown on macOS.
- `build.mjs` packages the integration source and EN/DE translations into
  `dist/sonos-mcp-<version>.zip` and reports its SHA-256.
- `dist/`, browser artifacts, runtime state and credentials are ignored.

## Credentials and removal

Home Assistant stores OAuth tokens in its normal config-entry storage.
Protect HA backups accordingly. Do not copy `.storage/` into this repository.

To remove the integration, deselect its tool API from conversation agents,
delete its HA integration entry, remove only `custom_components/sonos_mcp/`
and restart HA. The normal Sonos integration is independent.

## References

- [Sonos OAuth metadata](https://mcp.ws.sonos.com/.well-known/oauth-authorization-server)
- [Sonos protected-resource metadata](https://mcp.ws.sonos.com/.well-known/oauth-protected-resource)
- [HA 2026.9.4 MCP implementation](https://github.com/home-assistant/core/tree/2026.9.4/homeassistant/components/mcp)
- [HA 2026.9.4 OAuth helpers](https://github.com/home-assistant/core/blob/2026.9.4/homeassistant/helpers/config_entry_oauth2_flow.py)
- [HA 2026.12.2 MCP implementation](https://github.com/home-assistant/core/tree/2026.12.2/homeassistant/components/mcp)
