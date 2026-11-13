import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/state.js', import.meta.url), 'utf8');
const {newSessionId} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);

test('session ID fallback uses cryptographic random bytes', () => {
    globalThis.window = {crypto: {getRandomValues: (bytes) => bytes.fill(42)}};
    try {
        assert.equal(newSessionId(), '2a'.repeat(16));
    } finally {
        delete globalThis.window;
    }
});
