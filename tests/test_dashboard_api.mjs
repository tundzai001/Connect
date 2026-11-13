import assert from 'node:assert/strict';
import test from 'node:test';

const {api} = await import('../aitogy.click/frontend/js/dashboard/api.js');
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
