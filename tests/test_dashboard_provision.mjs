import {createBackend} from '../aitogy.click/frontend/js/dashboard/api.js';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8'))
    .replace(/^import .*;\r?\n/gm, '')
    .replace(/^try \{ await bootDashboard\(\); \} catch \(error\) \{ handleBootError\(error\); \}$/m, '');
const apiSource = await readFile(new URL('../aitogy.click/frontend/js/dashboard/api.js', import.meta.url), 'utf8');
const waiter = apiSource.slice(apiSource.indexOf('export async function waitForCommand')).replace('export ', '');
let run = 0;

async function scenario(api) {
    const nodes = new Map();
    const node = (selector) => {
        if (!nodes.has(selector)) nodes.set(selector, {
            value: 'Pi office', textContent: '', hidden: true, disabled: false, open: true,
            classList: {remove() {}, add() {}},
            setAttribute() {}, removeAttribute() {}, focus() {},
            close() { this.open = false; }, showModal() { this.open = true; },
        });
        return nodes.get(selector);
    };
    node('#provisionForm').querySelectorAll = () => [node('#provisionName'), node('#submitProvision'), node('#cancelProvision')];
    const state = {provisioningDeviceId: 'pi', devices: []}; // Device is hidden by a list filter.
    let now = 0;
    globalThis.provisionHarness = {api, backend: createBackend(api), state, node, now: () => now};
    globalThis.window = {setTimeout: (callback, milliseconds) => { now += milliseconds; queueMicrotask(callback); }};
    const moduleSource = `const {api, backend, state, node: $, now} = globalThis.provisionHarness; const Date = {now};\n${waiter}\n${source}\nrefresh = async () => {}; export {submitProvision, closeProvision, openProvision}; // ${run++}`;
    const actions = await import(`data:text/javascript;base64,${Buffer.from(moduleSource).toString('base64')}`);
    return {node, state, ...actions, submit: () => actions.submitProvision({preventDefault() {}})};
}

test('activation waits for ACK and reads the device outside filtered lists', async () => {
    let reads = 0;
    let posts = 0;
    const ui = await scenario(async (path, options) => {
        if (options?.method === 'POST') { posts++; return {command_id: 'one'}; }
        if (path.startsWith('/api/commands/')) return {status: 'completed'};
        reads++;
        return {device: {provisioned: reads > 1}};
    });
    await ui.submit();
    assert.equal(posts, 1);
    assert.equal(reads, 2);
    assert.equal(ui.node('#provisionDialog').open, false);
});

test('duplicate submissions and closing while sending cannot interrupt activation', async () => {
    let release;
    const response = new Promise((resolve) => { release = resolve; });
    let calls = 0;
    const ui = await scenario(async () => { calls++; return response; });
    const first = ui.submit();
    await ui.submit();
    let prevented = false;
    ui.closeProvision({preventDefault() { prevented = true; }});
    ui.openProvision('another-device');
    assert.equal(prevented, true);
    assert.equal(ui.state.provisioningDeviceId, 'pi');
    assert.equal(ui.node('#cancelProvision').disabled, true);
    assert.equal(calls, 1);
    release({device: {provisioned: true}});
    await first;
    assert.equal(ui.node('#submitProvision').disabled, false);
});

test('poll failure preserves the command and retries without rotating credentials', async () => {
    let posts = 0;
    let failed = false;
    let done = false;
    const ui = await scenario(async (path, options) => {
        if (options?.method === 'POST') { posts++; return {command_id: 'one'}; }
        if (path.startsWith('/api/commands/')) {
            if (!failed) { failed = true; throw new Error('Mất kết nối mạng'); }
            done = true;
            return {status: 'completed'};
        }
        return {device: {provisioned: done}};
    });
    await ui.submit();
    assert.equal(ui.node('#provisionDialog').open, true);
    assert.equal(ui.node('#submitProvision').textContent, 'Kiểm tra lại');
    ui.closeProvision();
    ui.openProvision('pi');
    assert.equal(ui.node('#provisionName').value, 'Pi office');
    await ui.submit();
    assert.equal(posts, 1);
    assert.equal(ui.node('#provisionDialog').open, false);
});

for (const status of ['failed', 'unavailable', 'expired']) {
    test(`${status} retains the dialog and allows a new request`, async () => {
        const ui = await scenario(async (path, options) => {
            if (options?.method === 'POST') return {command_id: 'one'};
            if (path.startsWith('/api/commands/')) return {status};
            return {device: {provisioned: false}};
        });
        await ui.submit();
        assert.equal(ui.node('#provisionDialog').open, true);
        assert.equal(ui.node('#provisionError').hidden, false);
        assert.equal(ui.node('#submitProvision').textContent, status === 'unavailable' ? 'Kiểm tra lại' : 'Kích hoạt agent');
        assert.equal(ui.node('#provisionName').disabled, status === 'unavailable');
    });
}

test('timeout keeps the original command available for checking', async () => {
    let posts = 0;
    const ui = await scenario(async (path, options) => {
        if (options?.method === 'POST') { posts++; return {command_id: 'one'}; }
        if (path.startsWith('/api/commands/')) return {status: 'sent'};
        return {device: {provisioned: false}};
    });
    await ui.submit();
    await ui.submit();
    assert.equal(posts, 1);
    assert.equal(ui.node('#provisionDialog').open, true);
    assert.equal(ui.node('#submitProvision').textContent, 'Kiểm tra lại');
});

test('a completed command without provisioned state never reports success', async () => {
    const ui = await scenario(async (path, options) => {
        if (options?.method === 'POST') return {command_id: 'one'};
        if (path.startsWith('/api/commands/')) return {status: 'completed'};
        return {device: {provisioned: false}};
    });
    await ui.submit();
    assert.equal(ui.node('#provisionDialog').open, true);
    assert.match(ui.node('#provisionError').textContent, /trạng thái chưa đồng bộ/);
});

test('whitespace-only names show validation without sending requests', async () => {
    let calls = 0;
    const ui = await scenario(async () => { calls++; });
    ui.node('#provisionName').value = '   ';
    await ui.submit();
    assert.equal(calls, 0);
    assert.equal(ui.node('#provisionError').hidden, false);
    assert.match(ui.node('#provisionError').textContent, /nhập tên/);
});

test('missing command IDs never poll undefined or report success', async () => {
    const paths = [];
    const ui = await scenario(async (path, options) => {
        paths.push(path);
        return options?.method === 'POST' ? {} : {device: {provisioned: false}};
    });
    await ui.submit();
    assert.equal(paths.some(path => path.startsWith('/api/commands/')), false);
    assert.equal(ui.node('#provisionDialog').open, true);
    assert.match(ui.node('#provisionError').textContent, /mã lệnh/);
});

test('lost POST response keeps the request ID across a page reload', async () => {
    const saved = new Map();
    globalThis.sessionStorage = {getItem: key => saved.get(key) || null, setItem: (key, value) => saved.set(key, value), removeItem: key => saved.delete(key)};
    const requestIds = [];
    let done = false;
    const server = async (path, options) => {
        if (options?.method === 'POST') {
            requestIds.push(JSON.parse(options.body).request_id);
            if (requestIds.length === 1) throw new Error('Response lost after commit');
            return {command_id: 'original-command'};
        }
        if (path.startsWith('/api/commands/')) { done = true; return {status: 'completed'}; }
        return {device: {provisioned: done}};
    };
    try {
        const firstPage = await scenario(server);
        await firstPage.submit();
        assert.equal(firstPage.node('#provisionDialog').open, true);
        const reloadedPage = await scenario(server);
        reloadedPage.openProvision('pi');
        assert.equal(reloadedPage.node('#provisionName').value, 'Pi office');
        await reloadedPage.submit();
        assert.equal(requestIds.length, 2);
        assert.equal(requestIds[0], requestIds[1]);
        assert.equal(reloadedPage.node('#provisionDialog').open, false);
        assert.equal(saved.size, 0);
    } finally {
        delete globalThis.sessionStorage;
    }
});
