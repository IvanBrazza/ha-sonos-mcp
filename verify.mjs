import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const mcpVersions = new Map([
  ["2026.9.4", "1.26.0"],
  ["2026.12.2", "2.3.0"],
]);
const haVersion = process.argv[2] ?? "2026.12.2";
assert(mcpVersions.has(haVersion), `Unsupported HA test version: ${haVersion}`);

const component = new URL("custom_components/sonos_mcp/", import.meta.url);
const manifest = JSON.parse(readFileSync(new URL("manifest.json", component)));
assert.equal(manifest.domain, "sonos_mcp");
assert.deepEqual(manifest.dependencies, ["mcp"]);
assert.deepEqual(manifest.requirements, []);
const strings = JSON.parse(readFileSync(new URL("strings.json", component)));
const en = JSON.parse(readFileSync(new URL("translations/en.json", component)));
const de = JSON.parse(readFileSync(new URL("translations/de.json", component)));
assert.deepEqual(en, strings);
assert.deepEqual(Object.keys(de.config.step), Object.keys(en.config.step));
assert.deepEqual(Object.keys(de.config.error), Object.keys(en.config.error));
assert.deepEqual(Object.keys(de.config.abort), Object.keys(en.config.abort));

assert.deepEqual(Object.keys(de.options.step), Object.keys(en.options.step));
assert.deepEqual(Object.keys(de.options.error), Object.keys(en.options.error));

// Exercise Python integration code with HA's actual pinned classes, not a JS imitation.
const nativeChecks = String.raw`
import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
import hashlib
import base64
import json
import sys
from tempfile import TemporaryDirectory
import time
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

if sys.argv[1] == '2026.12.2':
    import httpx2
    httpx2.alias_httpx()
import httpx
from homeassistant.core import HomeAssistant
from homeassistant import loader
from homeassistant.components.mcp import ModelContextProtocolAPI
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.helpers import device_registry, frame, llm
from homeassistant.helpers.update_coordinator import UpdateFailed
from mcp.types import InitializeResult, ListToolsResult
from homeassistant.helpers.config_entry_oauth2_flow import LocalOAuth2Implementation, OAuth2Session
from custom_components.sonos_mcp.oauth import SonosOAuth, register_client, MCP_URL, SCOPE
from custom_components.sonos_mcp.config_flow import SonosMcpConfigFlow

async def check_discovery(hass, ha_version):
    namespaced = ha_version == '2026.12.2'
    catalogues = {
        'primary': ['get_now_playing', 'pause'],
        'secondary': ['get_group_volume', 'resume'],
    }
    failing = set()
    initialization = InitializeResult.model_validate({
        'protocolVersion': '2025-06-18',
        'capabilities': {'tools': {}},
        'serverInfo': {'name': 'Sonos Remote', 'version': '1'},
    })

    @asynccontextmanager
    async def mcp_client(hass, url, token_manager):
        assert url == MCP_URL
        token = await token_manager()

        async def list_tools():
            if token in failing:
                raise TimeoutError('simulated discovery timeout')
            return ListToolsResult.model_validate({
                'tools': [
                    {'name': name, 'inputSchema': {'type': 'object'}}
                    for name in catalogues[token]
                ],
            })

        yield SimpleNamespace(list_tools=list_tools), initialization

    async def add_entry(options, *, version=2, token='primary'):
        entry = ConfigEntry(
            domain='sonos_mcp', title='Sonos MCP', source='user', version=version,
            minor_version=1, options=options, unique_id=None,
            subentries_data=None, discovery_keys=MappingProxyType({}),
            data={
                'client_id': 'saved-public-client', 'url': MCP_URL,
                'auth_implementation': 'sonos_mcp', 'extra': 'preserve this',
                'token': {'access_token': token, 'refresh_token': 'test-refresh',
                          'expires_in': 3600, 'expires_at': time.time() + 3600},
            },
        )
        assert 'server_name' not in entry.data
        original = deepcopy(dict(entry.data))
        await hass.config_entries.async_add(entry)
        assert {key: value for key, value in entry.data.items() if key != 'server_name'} == original
        return entry

    def raw_names(tools):
        return [tool.name for tool in tools]

    async def exposed(entry):
        api_id = f'sonos_mcp-{entry.entry_id}'
        context = llm.LLMContext(
            platform='conversation', context=None, language='en',
            assistant='conversation', device_id=None,
        )
        api = await llm.async_get_api(hass, api_id, context)
        assert isinstance(api.api, ModelContextProtocolAPI)
        return raw_names(api.tools)

    def expected_names(*names):
        return [f'sonos-remote__{name}' if namespaced else name for name in names]

    async def options_form(entry):
        return await hass.config_entries.options.async_init(entry.entry_id)

    def defaults(form):
        assert form['type'] == 'form'
        return {marker.schema: marker.default() for marker in form['data_schema'].schema}

    checks = 0
    with (
        patch('homeassistant.components.mcp.coordinator.mcp_client', mcp_client),
        patch('homeassistant.components.mcp.config_flow.mcp_client', mcp_client),
    ):
        # Real config-entry setup and API lookup reproduce the missing server_name bug.
        entry = await add_entry({})
        assert entry.state is ConfigEntryState.LOADED
        assert await exposed(entry) == expected_names('get_now_playing', 'pause')
        if namespaced:
            assert entry.data['server_name'] == 'Sonos Remote'
        unrestricted = await options_form(entry)
        assert defaults(unrestricted) == {'get_now_playing': True, 'pause': True}
        hass.config_entries.options.async_abort(unrestricted['flow_id'])
        checks += 1

        # Current and legacy restrictions survive setup and do not match renamed tools.
        restricted = await add_entry({'allowed_tools': ['get_group_volume']}, token='secondary')
        assert await exposed(restricted) == expected_names('get_group_volume')
        legacy = await add_entry({'allowed_tools': '  get_now_playing\n\nmissing  '}, version=1)
        assert legacy.options['allowed_tools'] == '  get_now_playing\n\nmissing  '
        assert await exposed(legacy) == expected_names('get_now_playing')
        checks += 1

        for empty in ([], ' \n '):
            migrated = await add_entry({'allowed_tools': empty, 'extra_option': True}, version=1)
            assert migrated.version == 2 and migrated.options == {'extra_option': True}
            assert await exposed(migrated) == expected_names('get_now_playing', 'pause')
        explicit = await add_entry({'allowed_tools': []})
        assert await exposed(explicit) == []
        checks += 1

        # A refresh replaces both catalogues, while an outage retains the last good data.
        coordinator = legacy.runtime_data
        catalogues['primary'] = ['pause', 'get_current_track', 'get_group_volume']
        await coordinator.async_refresh()
        assert raw_names(coordinator.all_tools) == catalogues['primary']
        assert await exposed(legacy) == []
        failing.add('primary')
        await coordinator.async_refresh()
        assert not coordinator.last_update_success
        assert isinstance(coordinator.last_exception, UpdateFailed)
        assert raw_names(coordinator.all_tools) == catalogues['primary']
        assert await exposed(legacy) == []
        failed_entry = await add_entry({})
        assert failed_entry.state is ConfigEntryState.SETUP_RETRY
        assert f'sonos_mcp-{failed_entry.entry_id}' not in {api.id for api in llm.async_get_apis(hass)}
        failing.clear()
        catalogues['primary'].append('get_now_playing')
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert await exposed(legacy) == expected_names('get_now_playing')
        assert raw_names(restricted.runtime_data.all_tools) == catalogues['secondary']
        assert await exposed(restricted) == expected_names('get_group_volume')
        checks += 1

        # HA saves options and reloads the entry. Disabled tools remain in the form.
        form = await options_form(restricted)
        assert defaults(form) == {'get_group_volume': True, 'resume': False}
        previous = restricted.runtime_data
        result = await hass.config_entries.options.async_configure(
            form['flow_id'], {'get_group_volume': False, 'resume': False}
        )
        assert result['type'] == 'create_entry'
        await hass.async_block_till_done()
        assert restricted.state is ConfigEntryState.LOADED and restricted.runtime_data is not previous
        assert restricted.options == {'allowed_tools': []}
        assert await exposed(restricted) == []
        form = await options_form(restricted)
        assert defaults(form) == {'get_group_volume': False, 'resume': False}
        result = await hass.config_entries.options.async_configure(
            form['flow_id'], {'get_group_volume': True, 'resume': False}
        )
        assert result['type'] == 'create_entry'
        await hass.async_block_till_done()
        assert await exposed(restricted) == expected_names('get_group_volume')
        checks += 1

        # Native MCP 401 reauth may supply only auth_header. Complete the flow after
        # token exchange with the real entry, then inspect the reloaded tool API.
        reauth = SonosMcpConfigFlow()
        reauth.hass = hass
        reauth.flow_id = 'reauth-flow'
        reauth.handler = 'sonos_mcp'
        reauth.context = {'source': 'reauth', 'entry_id': restricted.entry_id}
        confirm = await reauth.async_step_reauth({'auth_header': 'Bearer'})
        assert confirm['step_id'] == 'reauth_confirm'
        external = await reauth.async_step_reauth_confirm({})
        assert external['type'] == 'external'
        assert parse_qs(urlparse(external['url']).query)['client_id'] == ['saved-public-client']
        new_token = dict(restricted.data['token'], refresh_token='new-refresh')
        previous = restricted.runtime_data
        result = await reauth.async_oauth_create_entry({
            'auth_implementation': 'sonos_mcp', 'token': new_token,
        })
        await hass.async_block_till_done()
        assert result['type'] == 'abort' and result['reason'] == 'reauth_successful'
        assert restricted.data['token'] == new_token
        assert restricted.data['extra'] == 'preserve this'
        assert restricted.options == {'allowed_tools': ['get_group_volume']}
        assert restricted.runtime_data is not previous
        assert await exposed(restricted) == expected_names('get_group_volume')
        checks += 1

        # The form reports an unavailable catalogue without changing the options.
        catalogues['secondary'] = []
        await restricted.runtime_data.async_refresh()
        form = await options_form(restricted)
        assert form['errors'] == {'base': 'no_tools'}
        assert restricted.options == {'allowed_tools': ['get_group_volume']}
        hass.config_entries.options.async_abort(form['flow_id'])
        checks += 1
    return checks


async def check(hass, ha_version):
    checks = 0

    for path in Path('custom_components/sonos_mcp').glob('*.py'):
        compile(path.read_text(), str(path), 'exec')
    checks += 1

    impl = SonosOAuth(hass, 'test-public-client')
    url = await impl.async_generate_authorize_url('test-flow')
    params = parse_qs(urlparse(url).query)
    assert urlparse(url).netloc == 'mcp.ws.sonos.com'
    assert params['redirect_uri'] == ['https://my.home-assistant.io/redirect/oauth']
    assert params['resource'] == [MCP_URL]
    assert params['scope'] == [SCOPE]
    assert params['code_challenge_method'] == ['S256']
    expected = base64.urlsafe_b64encode(hashlib.sha256(impl.code_verifier.encode('ascii')).digest()).decode().rstrip('=')
    assert params['code_challenge'] == [expected]
    assert impl.client_secret == ''
    assert 'state' in params and 'code_verifier' not in params and 'client_secret' not in params
    checks += 1

    with patch.object(LocalOAuth2Implementation, '_token_request', new_callable=AsyncMock) as token:
        token.return_value = {'access_token': 'test', 'expires_in': 3600}
        await impl.async_resolve_external_data({'code': 'test-code', 'state': {'redirect_uri': params['redirect_uri'][0]}})
        payload = token.call_args.args[0]
        assert payload['resource'] == MCP_URL
        assert payload['code_verifier'] == impl.code_verifier
        assert payload['grant_type'] == 'authorization_code'
        assert 'client_secret' not in payload
        await impl._async_refresh_token({'refresh_token': 'test-refresh'})
        payload = token.call_args.args[0]
        assert payload['resource'] == MCP_URL
        assert payload['grant_type'] == 'refresh_token'
        assert payload['client_id'] == 'test-public-client'
        assert 'client_secret' not in payload
    checks += 1

    fake_client = SimpleNamespace(post=AsyncMock(return_value=httpx.Response(201, json={
        'client_id': 'registered-client', 'token_endpoint_auth_method': 'none'
    }, request=httpx.Request('POST', 'https://mcp.ws.sonos.com/mcp-oauth/register'))))
    with patch('custom_components.sonos_mcp.oauth.get_async_client', return_value=fake_client):
        assert await register_client(hass) == 'registered-client'
        metadata = fake_client.post.call_args.kwargs['json']
        assert metadata['redirect_uris'] == params['redirect_uri']
        assert metadata['token_endpoint_auth_method'] == 'none'
        assert 'client_secret' not in metadata
        for response in ({}, {'client_id': ''}, {'client_id': 'invalid', 'token_endpoint_auth_method': 'client_secret_post'}):
            fake_client.post.return_value = httpx.Response(201, json=response,
                request=httpx.Request('POST', 'https://mcp.ws.sonos.com/mcp-oauth/register'))
            try:
                await register_client(hass)
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid public client accepted')
    checks += 1

    flow = SonosMcpConfigFlow()
    flow.hass = hass
    flow.flow_id = 'test-flow'
    flow.handler = 'sonos_mcp'
    flow.context = {'source': 'user'}
    initial = await flow.async_step_user()
    assert initial['type'] == 'form' and initial['step_id'] == 'user'
    with patch('custom_components.sonos_mcp.config_flow.register_client', new_callable=AsyncMock, return_value='registered-client'):
        external = await flow.async_step_user({})
    assert external['type'] == 'external' and external['step_id'] == 'auth'
    assert parse_qs(urlparse(external['url']).query)['code_challenge_method'] == ['S256']
    checks += 1

    with patch('custom_components.sonos_mcp.config_flow.register_client', new_callable=AsyncMock, side_effect=ValueError('test')):
        failure = await flow.async_step_user({})
    assert failure['errors'] == {'base': 'cannot_register'}
    checks += 1

    checks += await check_discovery(hass, ha_version)

    # HA owns expiry checks, serialization of concurrent refreshes and persistence.
    persisted = []
    expired_entry = SimpleNamespace(data={'client_id': 'test-public-client', 'token': {
        'access_token': 'old-access', 'refresh_token': 'old-refresh',
        'expires_in': 3600, 'expires_at': time.time() - 1,
    }})
    def save(entry, *, data):
        entry.data = data
        persisted.append(data)
    session = OAuth2Session(hass, expired_entry, impl)
    with patch.object(hass.config_entries, 'async_update_entry', side_effect=save), patch.object(
        LocalOAuth2Implementation, '_token_request', new_callable=AsyncMock
    ) as request:
        request.return_value = {'access_token': 'new-access', 'refresh_token': 'rotated-refresh', 'expires_in': '3600'}
        await asyncio.gather(*(session.async_ensure_token_valid() for _ in range(8)))
        request.assert_awaited_once()
        payload = request.call_args.args[0]
        assert payload == {'grant_type': 'refresh_token', 'client_id': 'test-public-client',
                           'refresh_token': 'old-refresh', 'resource': MCP_URL}
        assert len(persisted) == 1 and session.valid_token
        assert session.token['refresh_token'] == 'rotated-refresh'
        assert session.token['expires_at'] > time.time() + 3500
        # A new session after reload must use the persisted rotated refresh token.
        session.token['expires_at'] = time.time() - 1
        request.reset_mock()
        request.return_value = {'access_token': 'latest-access', 'expires_in': 3600}
        reloaded = OAuth2Session(hass, expired_entry, SonosOAuth(hass, 'test-public-client'))
        await reloaded.async_ensure_token_valid()
        assert request.call_args.args[0]['refresh_token'] == 'rotated-refresh'
        assert reloaded.token['refresh_token'] == 'rotated-refresh'
        assert reloaded.token['access_token'] == 'latest-access'
        assert len(persisted) == 2
    checks += 1

    print(json.dumps({"ha_version": ha_version, "native_checks_passed": checks}))


async def main():
    with TemporaryDirectory(prefix='sonos-mcp-test-') as config_dir:
        Path(config_dir, 'custom_components').symlink_to(Path.cwd() / 'custom_components')
        hass = HomeAssistant(config_dir)
        loader.async_setup(hass)
        frame.async_setup(hass)
        hass.config.components.add('my')
        hass.config.components.add('sonos_mcp')
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        device_registry.async_setup(hass)
        await device_registry.async_load(hass)
        try:
            await check(hass, sys.argv[1])
        finally:
            for entry in hass.config_entries.async_loaded_entries('sonos_mcp'):
                await hass.config_entries.async_unload(entry.entry_id)
            await hass.async_stop(force=True)


asyncio.run(main())
`;

const result = spawnSync("uv", [
  "run", "--python", "3.14",
  "--with", `homeassistant==${haVersion}`, "--with", `mcp==${mcpVersions.get(haVersion)}`,
  "python", "-c", nativeChecks, haVersion,
], { cwd: root, encoding: "utf8", timeout: 600_000, maxBuffer: 4 * 1024 * 1024 });
process.stdout.write(result.stdout ?? "");
process.stderr.write(result.stderr ?? "");
assert.equal(result.status, 0, result.error?.message ?? "Native HA checks failed");
console.log("Manifest and DE/EN translations: OK");
