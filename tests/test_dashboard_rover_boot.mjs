import assert from 'node:assert/strict';
import test from 'node:test';

class Node {
    constructor(value = '') {
        this.value = value;
        this.textContent = '';
        this.hidden = true;
        this.disabled = false;
        this.listeners = {};
        this.options = [];
        this.classList = {add() {}, remove() {}, toggle() {}};
    }
    addEventListener(type, handler) { this.listeners[type] = handler; }
    setAttribute() {}
    removeAttribute() {}
    querySelectorAll() { return []; }
    replaceChildren(...children) { this.options = children; }
    add(option) { this.options.push(option); }
    showModal() { this.open = true; }
    close() { this.open = false; }
    focus() {}
}

test('Rover create and reset flows run through the mounted dashboard handlers', async () => {
    const globalKeys = ['location', 'history', 'document', 'localStorage', 'window', 'React', 'CustomEvent', 'Event', 'Option', 'crypto', 'fetch'];
    const previousGlobals = new Map(globalKeys.map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
    const nodeIds = [
        'app-root', 'auth-loading', 'accountEmail', 'avatarInitial', 'roverCreateProject', 'roverCreateDevice',
        'roverCreateName', 'roverCreateWebsocket', 'roverCreateHost', 'roverCreatePort', 'roverCreateUsername',
        'roverCreatePassword', 'roverCreateMountpoint', 'roverCreateError', 'roverCreateStatus', 'submitRoverCreate',
        'roverCreateForm', 'roverCreateDialog', 'roverResetId', 'roverResetConfirm', 'roverResetStatus',
        'confirmRoverReset', 'roverResetDialog', 'roverResetForm',
    ];
    const nodes = Object.fromEntries(nodeIds.map(id => [id, new Node()]));
    nodes['auth-loading'].remove = () => {};
    nodes.roverCreateDevice.replaceChildren = function (...options) { this.options = options; };
    nodes.roverCreateDevice.add = function (option) { this.options.push(option); };
    nodes.roverCreateForm.querySelectorAll = () => [nodes.roverCreateName, nodes.submitRoverCreate];
    nodes.roverResetForm.querySelectorAll = () => [nodes.roverResetConfirm, nodes.confirmRoverReset];
    nodes.roverCreateName.value = 'Survey rover';
    nodes.roverCreateWebsocket.value = 'wss://connect.aitogy.com:443';
    nodes.roverCreateHost.value = 'caster.example.com';
    nodes.roverCreatePort.value = '2101';
    nodes.roverCreateUsername.value = 'operator';
    nodes.roverCreatePassword.value = 'secret';
    nodes.roverCreateMountpoint.value = 'RTCM32';

    const documentHandlers = {};
    globalThis.location = {hash: '', pathname: '/devices', search: '?type=rover_monitoring', href: 'https://connect.example/devices?type=rover_monitoring', origin: 'https://connect.example'};
    globalThis.history = {pushState() {}, replaceState() {}};
    globalThis.document = {
        getElementById: id => nodes[id] || null,
        querySelector: selector => nodes[selector.slice(1)] || null,
        querySelectorAll: () => [],
        addEventListener(type, handler) { (documentHandlers[type] ||= []).push(handler); },
        documentElement: {dataset: {}}, visibilityState: 'visible',
    };
    globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
    globalThis.window = {
        ReactDOM: {createRoot: () => ({render(element) { element.props.onReady(); }})},
        addEventListener() {}, dispatchEvent() {}, setTimeout() { return 1; }, clearTimeout() {}, setInterval() {},
        matchMedia: () => ({matches: false, addEventListener() {}}),
        location: {pathname: '/devices', assign() {}},
    };
    globalThis.React = {createElement: (type, props, ...children) => ({type, props, children})};
    globalThis.CustomEvent = class { constructor(type, options) { this.type = type; this.detail = options?.detail; } };
    globalThis.Event = class { constructor(type) { this.type = type; } };
    globalThis.Option = class { constructor(text, value) { this.textContent = text; this.value = value; } };
    Object.defineProperty(globalThis, 'crypto', {value: {randomUUID: () => 'request-1'}, configurable: true, writable: true});

    const requests = [];
    const devices = [
        {id: 'rover-1', name: 'Rover chip', device_type: 'rover_monitoring', provisioned: false, mqtt_connected: true},
        {id: 'offline', device_type: 'rover_monitoring', provisioned: false},
        {id: 'base', device_type: 'fixed_base', provisioned: false, mqtt_connected: true},
    ];
    globalThis.fetch = async (path, options = {}) => {
        requests.push([path, options]);
        let body = {};
        if (path === '/api/auth/me') body = {user: {username: 'Rover operator', role: 'admin'}};
        else if (path === '/api/networks') body = {networks: [{id: 'project-1', name: 'Mông Dương'}]};
        else if (path === '/health/ready') body = {mqtt: true};
        else if (path.startsWith('/api/devices?')) body = {devices};
        else if (path === '/api/devices/rover-1/placement' && options.method === 'PUT') body = {ok: true};
        else if (path === '/api/devices/rover-1/provision' && options.method === 'POST') body = {command_id: 'provision-1'};
        else if (path === '/api/devices/rover-1/rover/ntrip' && options.method === 'PUT') body = {command_id: 'config-1'};
        else if (path === '/api/commands/provision-1' || path === '/api/commands/config-1' || path === '/api/commands/reset-1') body = {status: 'completed'};
        else if (path === '/api/devices/rover-1/rover/reset' && options.method === 'POST') body = {command_id: 'reset-1'};
        else if (path === '/api/devices/rover-1/rover/reset/finalize' && options.method === 'POST') body = {ok: true};
        else throw new Error(`Unexpected request: ${path}`);
        return {ok: true, status: 200, json: async () => body};
    };

    try {
        await import('../aitogy.click/frontend/js/dashboard/main.js?rover-boot-flow');
        const {state} = await import('../aitogy.click/frontend/js/dashboard/state.js');
        state.monitorProject = 'project-1';
        const createClick = {target: {closest: selector => selector === '[data-action="create-rover"]' ? {} : null}};
        await Promise.all(documentHandlers.click.map(handler => handler(createClick)));
        assert.deepEqual(nodes.roverCreateDevice.options.map(option => option.value), ['', 'rover-1']);
        nodes.roverCreateDevice.value = 'rover-1';
        await nodes.roverCreateForm.listeners.submit({preventDefault() {}, currentTarget: nodes.roverCreateForm});
        const provisionRequest = requests.find(([path]) => path.endsWith('/rover-1/provision'));
        const configRequest = requests.find(([path]) => path.endsWith('/rover-1/rover/ntrip'));
        assert.equal(JSON.parse(provisionRequest[1].body).websocket_base_url, 'wss://connect.aitogy.com:443');
        assert.equal(JSON.parse(provisionRequest[1].body).request_id, 'request-1');
        assert.deepEqual(JSON.parse(configRequest[1].body), {
            name: 'Survey rover', websocket_base_url: 'wss://connect.aitogy.com:443',
            host: 'caster.example.com', port: 2101, username: 'operator', password: 'secret', mountpoint: 'RTCM32',
        });
        assert.match(nodes.roverCreateStatus.textContent, /Tạo Rover và lưu cấu hình thành công/);

        const resetButton = {dataset: {deviceId: 'rover-1'}};
        const clickEvent = {target: {closest: selector => selector === '[data-action="reset-rover"]' ? resetButton : null}};
        await Promise.all(documentHandlers.click.map(handler => handler(clickEvent)));
        assert.equal(nodes.roverResetId.textContent, 'rover-1');
        nodes.roverResetConfirm.value = 'rover-1';
        await nodes.roverResetForm.listeners.submit({preventDefault() {}, currentTarget: nodes.roverResetForm});
        assert(requests.some(([path]) => path === '/api/devices/rover-1/rover/reset/finalize'));
        assert.match(nodes.roverResetStatus.textContent, /Đã xác nhận reset/);
    } finally {
        for (const key of globalKeys) {
            const descriptor = previousGlobals.get(key);
            if (descriptor) Object.defineProperty(globalThis, key, descriptor);
            else delete globalThis[key];
        }
    }
});
