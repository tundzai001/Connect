import assert from 'node:assert/strict';
import test from 'node:test';

async function boot(status) {
    const loading = {textContent: '', setAttribute(name, value) { this[name] = value; }};
    let redirect = '';
    globalThis.React = {createElement: (type, props) => ({type, props})};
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


test('dashboard waits for authentication before mounting the application', async () => {
    const calls = [];
    let finishAuth;
    const auth = new Promise(resolve => { finishAuth = resolve; });
    const nodes = {
        'app-root': {},
        'auth-loading': {remove() { calls.push('remove-loading'); }},
        accountEmail: {}, avatarInitial: {},
    };
    globalThis.location = {hash: '', pathname: '/dashboard', search: ''};
    globalThis.document = {
        getElementById: id => nodes[id] || null,
        querySelector: selector => nodes[selector.slice(1)] || null,
        querySelectorAll: () => [], addEventListener() {},
        documentElement: {dataset: {}}, visibilityState: 'visible',
    };
    globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
    globalThis.window = {
        ReactDOM: {createRoot: () => ({render(element) { calls.push('mount'); element.props.onReady(); }})},
        addEventListener() {}, dispatchEvent() {}, setTimeout, clearTimeout, setInterval() {},
    };
    globalThis.CustomEvent = class { constructor(type, options) { this.type = type; this.detail = options?.detail; } };
    globalThis.fetch = async path => {
        calls.push(path);
        if (path === '/api/auth/me') return auth;
        return {ok: true, status: 200, json: async () => ({networks: [], mqtt_connected: true})};
    };
    const starting = import('../aitogy.click/frontend/js/dashboard/main.js?boot=success');
    await new Promise(setImmediate);
    assert.deepEqual(calls, ['/api/auth/me']);
    finishAuth({ok: true, status: 200, json: async () => ({user: {username: 'Alice'}})});
    await starting;
    assert(calls.indexOf('mount') > calls.indexOf('/api/auth/me'));
    assert(calls.indexOf('remove-loading') > calls.indexOf('mount'));
    assert.equal(nodes.accountEmail.textContent, 'Alice');
});
