import assert from 'node:assert/strict';
import test from 'node:test';

class MemoryStorage {
    constructor() {
        this.store = new Map();
    }
    getItem(key) {
        return this.store.has(key) ? this.store.get(key) : null;
    }
    setItem(key, value) {
        this.store.set(key, String(value));
    }
    removeItem(key) {
        this.store.delete(key);
    }
    clear() {
        this.store.clear();
    }
}

test('auth module manages session cleanly without persisting tokens in client storage', async () => {
    globalThis.localStorage = new MemoryStorage();
    globalThis.sessionStorage = new MemoryStorage();

    const {
        clearToken,
        getToken,
        hasToken,
        isRemembered,
        setToken,
    } = await import('../aitogy.click/frontend/js/auth.js');

    assert.equal(getToken(), null);
    assert.equal(hasToken(), false);
    assert.equal(isRemembered(), false);

    // setToken purges any lingering client-side tokens for security
    globalThis.localStorage.setItem('access_token', 'stale');
    setToken('new-token', true);
    assert.equal(globalThis.localStorage.getItem('access_token'), null);
    assert.equal(globalThis.sessionStorage.getItem('access_token'), null);

    // clearToken also clears storage and triggers logout
    globalThis.fetch = async (url) => {
        assert.equal(url, '/api/auth/logout');
        return {ok: true};
    };
    await clearToken();
    assert.equal(globalThis.localStorage.getItem('access_token'), null);
});
