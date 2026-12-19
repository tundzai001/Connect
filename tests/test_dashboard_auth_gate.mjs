import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8'))
    .replace(/^import .*;\r?\n/gm, '')
    .replace(/^try \{ await bootDashboard\(\); \} catch \(error\) \{ handleBootError\(error\); \}$/m, '');
const harness = `const state = {}; const {api, mountDashboard} = globalThis.authGateHarness; const backend = {currentUser: api};\n${source}\nexport {bootDashboard};`;

test('dashboard waits for authentication before rendering', async () => {
    let resolveAuth;
    let mounted = false;
    const stop = new Error('mounted');
    globalThis.authGateHarness = {
        api: () => new Promise((resolve) => { resolveAuth = resolve; }),
        mountDashboard: async () => { mounted = true; throw stop; },
    };
    const module = await import(`data:text/javascript;base64,${Buffer.from(harness).toString('base64')}#success`);
    const boot = module.bootDashboard();
    assert.equal(mounted, false);
    resolveAuth({user: {username: 'test'}});
    await assert.rejects(boot, (error) => error === stop);
    assert.equal(mounted, true);
});

test('failed authentication never renders dashboard', async () => {
    let mounted = false;
    const unauthorized = Object.assign(new Error('unauthorized'), {status: 401});
    globalThis.authGateHarness = {
        api: async () => { throw unauthorized; },
        mountDashboard: async () => { mounted = true; },
    };
    const module = await import(`data:text/javascript;base64,${Buffer.from(harness).toString('base64')}#failure`);
    await assert.rejects(module.bootDashboard(), (error) => error === unauthorized);
    assert.equal(mounted, false);
});
