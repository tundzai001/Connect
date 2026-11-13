import assert from 'node:assert/strict';
import test from 'node:test';

const {newSessionId} = await import('../aitogy.click/frontend/js/dashboard/state.js');

test('session ID fallback uses cryptographic random bytes', () => {
    globalThis.window = {crypto: {getRandomValues: (bytes) => bytes.fill(42)}};
    try {
        assert.equal(newSessionId(), '2a'.repeat(16));
    } finally {
        delete globalThis.window;
    }
});
