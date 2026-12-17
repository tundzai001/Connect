import assert from 'node:assert/strict';
import test from 'node:test';

const {api} = await import('../aitogy.click/frontend/js/api.js');
globalThis.window = {setTimeout, clearTimeout};
globalThis.localStorage = {getItem: () => 'access-token'};

function pendingUntilAbort(signal) {
    return new Promise((resolve, reject) => {
        signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), {once: true});
    });
}

test('successful API requests preserve authentication and return data', async () => {
    globalThis.fetch = async (path, options) => {
        assert.equal(path, '/api/devices');
        assert.equal(options.headers.Authorization, 'Bearer access-token');
        assert.equal(options.credentials, 'same-origin');
        return {ok: true, status: 200, json: async () => ({devices: []})};
    };
    assert.deepEqual(await api('/api/devices'), {devices: []});
});

test('known server errors are localized without changing the status', async () => {
    globalThis.fetch = async () => ({ok: false, status: 403, json: async () => ({detail: 'administrator access required'})});
    await assert.rejects(api('/api/devices'), (error) => error.status === 403 && error.message === 'Bạn cần quyền quản trị viên để thực hiện thao tác này.');
});

test('an unresponsive server is aborted and produces a readable error', {timeout: 2000}, async () => {
    globalThis.fetch = (path, {signal}) => pendingUntilAbort(signal);
    await assert.rejects(api('/api/devices', {timeoutMs: 20}), /Máy chủ phản hồi quá lâu/);
});

test('timeout also covers a response body that never finishes', {timeout: 2000}, async () => {
    globalThis.fetch = async (path, {signal}) => ({
        ok: true, status: 200, json: () => pendingUntilAbort(signal),
    });
    await assert.rejects(api('/api/devices', {timeoutMs: 20}), /Máy chủ phản hồi quá lâu/);
});


test('network failures show a readable message without claiming the action was not applied', async () => {
    globalThis.fetch = async () => { throw new TypeError('Failed to fetch'); };
    await assert.rejects(api('/api/devices'), /Không kết nối được máy chủ/);
});

test('central API client encodes identifiers and preserves request methods and bodies', async () => {
    const {createBackend} = await import('../aitogy.click/frontend/js/api.js');
    const calls = [];
    const client = createBackend(async (path, options) => { calls.push({path, options}); return {}; });
    await client.provisionDevice('pi/1', {name: 'Pi', request_id: 'abc'});
    await client.updateMember('net/1', 'user@x', true, false, true);
    await client.cancelInvitation('net/1', 'inv 2');
    assert.equal(calls[0].path, '/api/devices/pi%2F1/provision');
    assert.equal(calls[0].options.method, 'POST');
    assert.deepEqual(JSON.parse(calls[0].options.body), {name: 'Pi', request_id: 'abc'});
    assert.equal(calls[1].path, '/api/networks/net%2F1/members/user%40x/sudo');
    assert.equal(calls[1].options.method, 'PUT');
    assert.deepEqual(JSON.parse(calls[1].options.body), {allowed: true});
    assert.equal(calls[2].path, '/api/networks/net%2F1/invitations/inv%202');
    assert.equal(calls[2].options.method, 'DELETE');
});

test('login uses JSON and does not send the dashboard token', async () => {
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    let request;
    globalThis.fetch = async (path, options) => { request = {path, options}; return {ok: true}; };
    await backend.login('/api/auth/login', 'alice', 'password');
    assert.equal(request.path, '/api/auth/login');
    assert.deepEqual(request.options.headers, {'Content-Type': 'application/json'});
    assert.deepEqual(JSON.parse(request.options.body), {username: 'alice', password: 'password'});
});

test('central API client routes dashboard operations to their contracts', async () => {
    const {createBackend} = await import('../aitogy.click/frontend/js/api.js');
    const calls = [];
    const client = createBackend(async (path, options) => { calls.push({path, options}); return {}; });
    const cases = [
        ['currentUser', [], '/api/auth/me'], ['health', [], '/health/ready'],
        ['devices', ['?q=pi'], '/api/devices?q=pi'], ['device', ['d'], '/api/devices/d'],
        ['deviceHealth', ['d'], '/api/devices/d/health'], ['deviceInventory', ['d'], '/api/devices/d/inventory'],
        ['deviceTags', ['d'], '/api/devices/d/tags'], ['saveDeviceTags', ['d', {site: 'hn'}], '/api/devices/d/tags', 'POST', {tags: {site: 'hn'}}],
        ['deviceSession', ['d'], '/api/devices/d/session', 'POST'], ['renameDevice', ['d', 'Pi'], '/api/devices/d/rename', 'POST', {name: 'Pi'}],
        ['placeDevice', ['d', 'g'], '/api/devices/d/placement', 'PUT', {group_id: 'g'}], ['removeDevice', ['d'], '/api/devices/d', 'DELETE'],
        ['createPairingToken', ['n', 'g'], '/api/tokens/create', 'POST', {network_id: 'n', group_id: 'g'}],
        ['auditEvents', ['?limit=2'], '/api/audit-events?limit=2'], ['networks', [], '/api/networks'],
        ['createNetwork', ['N'], '/api/networks', 'POST', {name: 'N'}], ['renameNetwork', ['n', 'N'], '/api/networks/n', 'PATCH', {name: 'N'}],
        ['removeNetwork', ['n'], '/api/networks/n', 'DELETE'], ['groups', ['n'], '/api/networks/n/groups'],
        ['createGroup', ['n', 'G'], '/api/networks/n/groups', 'POST', {name: 'G'}], ['renameGroup', ['g', 'G'], '/api/groups/g', 'PATCH', {name: 'G'}],
        ['removeGroup', ['g'], '/api/groups/g', 'DELETE'], ['members', ['n'], '/api/networks/n/members'], ['invitations', ['n'], '/api/networks/n/invitations'],
        ['addMember', ['n', true, {email: 'a@b'}], '/api/networks/n/invitations', 'POST', {email: 'a@b'}],
        ['addMember', ['n', false, {username: 'a'}], '/api/networks/n/users', 'POST', {username: 'a'}],
        ['removeMember', ['n', 'u'], '/api/networks/n/members/u', 'DELETE'],
        ['updateMember', ['n', 'u', false, true, 'member'], '/api/networks/n/members/u', 'PATCH', {role: 'member'}],
        ['command', ['c', {timeoutMs: 20}], '/api/commands/c'],
    ];
    for (const [name, args, path, method, body] of cases) {
        await client[name](...args);
        const call = calls.at(-1);
        assert.equal(call.path, path, name);
        if (method) assert.equal(call.options.method, method, name);
        if (body) assert.deepEqual(JSON.parse(call.options.body), body, name);
    }
});

test('public requests keep their cache and authentication behavior', async () => {
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    const calls = [];
    globalThis.fetch = async (path, options) => { calls.push({path, options}); return {ok: true}; };
    const signal = new AbortController().signal;
    await backend.publicUser();
    await backend.publicSummary(signal);
    await backend.exportAudit('token');
    assert.equal(calls[0].path, '/api/auth/me');
    assert.equal(calls[0].options.credentials, 'same-origin');
    assert.equal(calls[0].options.cache, 'no-store');
    assert.equal(calls[0].options.headers.Authorization, 'Bearer access-token');
    assert.equal(calls[1].path, '/api/public/dashboard-summary');
    assert.equal(calls[1].options.signal, signal);
    assert.equal(calls[2].options.headers.Authorization, 'Bearer token');
});
