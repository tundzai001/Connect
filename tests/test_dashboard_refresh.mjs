import {createBackend} from '../aitogy.click/frontend/js/api.js';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

test('older refresh responses cannot overwrite a newer filter result', async () => {
    const source = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8'))
        .replace(/^import .*;\r?\n/gm, '').replace(/^try \{ await bootDashboard\(\); \} catch \(error\) \{ handleBootError\(error\); \}$/m, '');
    const pending = [];
    const state = {query: 'old', page: 1, pageSize: 10};
    let rendered = 0;
    const node = {setAttribute() {}, removeAttribute() {}};
    globalThis.refreshHarness = {
        state,
        $: selector => ['#deviceList', '#refreshButton', '#lastUpdated'].includes(selector) ? node : null,
        api: path => path.startsWith('/api/devices') ? new Promise(resolve => pending.push(resolve)) : Promise.resolve({mqtt: true}),
        renderDevices: () => { rendered++; }, refreshOpenHealth: async () => {},
    };
    globalThis.location = {pathname: '/dashboard', search: '', href: 'https://connect.test/dashboard', origin: 'https://connect.test'};
    globalThis.refreshHarness.backend = createBackend(globalThis.refreshHarness.api);
    const prefix = 'const {api, backend, state, $, renderDevices, refreshOpenHealth} = globalThis.refreshHarness;';
    const {refresh} = await import(`data:text/javascript;base64,${Buffer.from(`${prefix}\n${source}\nexport {refresh};`).toString('base64')}`);
    const first = refresh();
    state.query = 'new';
    const second = refresh();
    pending[1]({devices: [{id: 'new'}]});
    await second;
    pending[0]({devices: [{id: 'old'}]});
    await first;
    assert.equal(state.devices[0].id, 'new');
    assert.equal(rendered, 1);
    delete globalThis.refreshHarness;
    delete globalThis.location;
});

test('refresh reports device API errors and preserves selected filters', async () => {
    const source = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8'))
        .replace(/^import .*;\r?\n/gm, '').replace(/^try \{ await bootDashboard\(\); \} catch \(error\) \{ handleBootError\(error\); \}$/m, '');
    const state = {query: 'pi one', statusFilter: 'online', networkId: 'net', groupId: 'grp', page: 1, pageSize: 10};
    const node = {setAttribute() {}, removeAttribute() {}};
    let requested, shown;
    globalThis.refreshHarness = {
        state, $: selector => ['#deviceList', '#refreshButton', '#lastUpdated'].includes(selector) ? node : null,
        api: async path => { if (path.startsWith('/api/devices')) { requested = path; throw new Error('network down'); } return {mqtt: true}; },
        showDeviceError: error => { shown = error.message; },
    };
    globalThis.location = {pathname: '/dashboard', search: '', href: 'https://connect.test/dashboard', origin: 'https://connect.test'};
    globalThis.refreshHarness.backend = createBackend(globalThis.refreshHarness.api);
    const prefix = 'const {api, backend, state, $, showDeviceError} = globalThis.refreshHarness;';
    const {refresh} = await import(`data:text/javascript;base64,${Buffer.from(`${prefix}\n${source}\nexport {refresh};`).toString('base64')}`);
    await refresh();
    assert.equal(requested, '/api/devices?q=pi+one&status_filter=online&network_id=net&group_id=grp&device_type=fixed_base');
    assert.equal(shown, 'network down');
    assert.equal(node.textContent, 'Chưa đồng bộ được');
    delete globalThis.refreshHarness;
    delete globalThis.location;
});
