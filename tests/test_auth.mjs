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

test('auth token management identical to cors', async () => {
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

    // Default / session login (remember = false)
    setToken('session-jwt', false);
    assert.equal(getToken(), 'session-jwt');
    assert.equal(hasToken(), true);
    assert.equal(isRemembered(), false);
    assert.equal(globalThis.sessionStorage.getItem('access_token'), 'session-jwt');
    assert.equal(globalThis.localStorage.getItem('access_token'), null);

    // Remembered login (remember = true)
    setToken('persistent-jwt', true);
    assert.equal(getToken(), 'persistent-jwt');
    assert.equal(hasToken(), true);
    assert.equal(isRemembered(), true);
    assert.equal(globalThis.localStorage.getItem('access_token'), 'persistent-jwt');
    assert.equal(globalThis.sessionStorage.getItem('access_token'), null);

    // Clear token
    clearToken();
    assert.equal(getToken(), null);
    assert.equal(hasToken(), false);
    assert.equal(isRemembered(), false);
    assert.equal(globalThis.localStorage.getItem('access_token'), null);
    assert.equal(globalThis.sessionStorage.getItem('access_token'), null);
});
