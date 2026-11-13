import assert from 'node:assert/strict';
import test from 'node:test';

async function boot(status) {
    const loading = {textContent: '', setAttribute(name, value) { this[name] = value; }};
    let redirect = '';
    globalThis.React = {createElement() {}};
    globalThis.location = {hash: '', pathname: '/dashboard'};
    globalThis.window = {addEventListener() {}, setTimeout, clearTimeout, location: {pathname: '/dashboard', assign(value) { redirect = value; }}};
    globalThis.document = {querySelector: () => null, getElementById: id => id === 'auth-loading' ? loading : null};
    globalThis.localStorage = {getItem: () => null, removeItem() {}};
    globalThis.fetch = async () => ({status, ok: false, json: async () => ({detail: 'server failure'})});
    const originalError = console.error;
    console.error = () => {};
    try { await import(`../aitogy.click/frontend/js/dashboard/main.js?boot=${status}`); }
    finally { console.error = originalError; }
    return {loading, redirect};
}

test('dashboard displays an error if the authentication service fails', async () => {
    const {loading, redirect} = await boot(500);
    assert.equal(loading.role, 'alert');
    assert.match(loading.textContent, /Vui lòng tải lại trang/);
    assert.equal(redirect, '');
});

test('dashboard redirects an expired session to login', async () => {
    const {loading, redirect} = await boot(401);
    assert.equal(redirect, '/login?next=%2Fdashboard');
    assert.equal(loading.textContent, '');
});
