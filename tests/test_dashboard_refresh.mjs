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
    const prefix = 'const {api, state, $, renderDevices, refreshOpenHealth} = globalThis.refreshHarness;';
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
});
