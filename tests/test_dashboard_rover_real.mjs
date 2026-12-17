import assert from 'node:assert/strict';
import test from 'node:test';
import {backend} from '../aitogy.click/frontend/js/api.js';
import {state} from '../aitogy.click/frontend/js/dashboard/state.js';
import {bindManagement, setupPi, loadAudit, loadFirmwarePage, loadPairingGroups, loadRoverFirmwareReleases, moveDevice, openManageDevice, openPairing, saveDeviceName, unbindDevice} from '../aitogy.click/frontend/js/dashboard/management.js';

function element(extra = {}) {
    return {
        textContent: '', value: '', hidden: true, disabled: false,
        classList: {add() {}, remove() {}, toggle() {}},
        setAttribute() {}, removeAttribute() {}, addEventListener() {},
        querySelectorAll() { return []; }, ...extra,
    };
}

function installDocument(nodes, querySelectorAll = () => []) {
    const previous = globalThis.document;
    globalThis.document = {
        querySelector: selector => nodes[selector] || null,
        querySelectorAll,
        createElement: () => element(),
    };
    return () => {
        if (previous === undefined) delete globalThis.document;
        else globalThis.document = previous;
    };
}

function overrideBackend(values) {
    const previous = Object.fromEntries(Object.keys(values).map(key => [key, backend[key]]));
    Object.assign(backend, values);
    return () => Object.assign(backend, previous);
}

test('real Rover settings module loads and saves every editable connection field', async () => {
    const ids = [
        '#manageRoverSection', '#unbindDevice', '#roverFirmwareStatus', '#manageDeviceTitle', '#manageDeviceName',
        '#roverWebsocketUrl', '#roverNtripHost', '#roverNtripPort', '#roverNtripUsername', '#roverNtripMountpoint',
        '#roverNtripPassword', '#roverNtripPasswordState', '#manageDeviceGroup', '#manageDeviceDialog',
        '#manageDeviceForm', '#manageDeviceError',
    ];
    const nodes = Object.fromEntries(ids.map(id => [id, element()]));
    const inputs = [
        ['#manageDeviceName', 'Rover survey'], ['#roverWebsocketUrl', 'wss://relay.example:443'],
        ['#roverNtripHost', 'caster.example.com'], ['#roverNtripPort', '2102'],
        ['#roverNtripUsername', 'field-user'], ['#roverNtripPassword', 'secret'], ['#roverNtripMountpoint', 'RTCM32'],
    ];
    for (const [id, value] of inputs) nodes[id].value = value;
    nodes['#manageDeviceGroup'].append = () => {};
    nodes['#manageRoverSection'].querySelectorAll = () => inputs.map(([id]) => nodes[id]);
    nodes['#manageDeviceDialog'].showModal = () => { nodes['#manageDeviceDialog'].opened = true; };
    nodes['#manageDeviceDialog'].close = () => { nodes['#manageDeviceDialog'].opened = false; };
    const submit = element({textContent: 'Lưu cấu hình'});
    nodes['#manageDeviceForm'].querySelector = () => submit;
    nodes['#manageDeviceForm'].querySelectorAll = () => [...inputs.map(([id]) => nodes[id]), submit];
    nodes['#manageDeviceForm'].setAttribute = () => {};
    nodes['#manageDeviceForm'].removeAttribute = () => {};
    let saved;
    let refreshes = 0;
    const restoreDocument = installDocument(nodes);
    const restoreBackend = overrideBackend({
        device: async () => ({device: {device_type: 'rover_monitoring', name: 'Rover'}}),
        roverNtrip: async () => ({
            name: 'Rover survey', websocket_base_url: 'wss://relay.example:443', host: 'caster.example.com',
            port: 2102, username: 'field-user', mountpoint: 'RTCM32', password_configured: true,
        }),
        saveRoverNtrip: async (id, config) => { assert.equal(id, 'rover-1'); saved = config; return {command_id: 'cfg-1'}; },
        command: async id => { assert.equal(id, 'cfg-1'); return {status: 'completed'}; },
    });
    const previousGroups = state.groups;
    const previousManaging = state.managingDeviceId;
    state.groups = [];
    try {
        await openManageDevice('rover-1');
        assert.equal(nodes['#manageRoverSection'].hidden, false);
        assert.equal(nodes['#unbindDevice'].hidden, true);
        assert.equal(nodes['#roverWebsocketUrl'].value, 'wss://relay.example:443');
        assert.equal(nodes['#roverNtripPassword'].value, '');
        assert.match(nodes['#roverNtripPasswordState'].textContent, /đã được lưu/);

        nodes['#roverNtripPassword'].value = 'secret';
        await saveDeviceName({preventDefault() {}}, async () => { refreshes++; });
        assert.deepEqual(saved, {
            name: 'Rover survey', websocket_base_url: 'wss://relay.example:443', host: 'caster.example.com',
            port: 2102, username: 'field-user', password: 'secret', mountpoint: 'RTCM32',
        });
        assert.equal(refreshes, 1);
        assert.equal(nodes['#manageDeviceDialog'].opened, false);
        assert.equal(submit.disabled, false);
    } finally {
        state.groups = previousGroups;
        state.managingDeviceId = previousManaging;
        restoreBackend();
        restoreDocument();
    }
});

test('real Rover firmware views render releases and handle empty and offline responses', async () => {
    const nodes = {
        '#roverFirmwareReleaseList': element(), '#roverFirmwareReleaseCount': element(),
        '#refreshFirmwarePage': element(),
    };
    const restoreDocument = installDocument(nodes);
    const restoreBackend = overrideBackend({
        roverFirmwareReleases: async () => ({releases: [{
            version: 'v1.2.3', size: 2048, uploaded_at: 'invalid-date', uploaded_by: 'field ops',
            is_latest: true, download_url: '/firmware/v1.2.3',
        }]}),
    });
    try {
        await loadRoverFirmwareReleases();
        assert.equal(nodes['#roverFirmwareReleaseCount'].textContent, '1 phiên bản');
        assert.match(nodes['#roverFirmwareReleaseList'].innerHTML, /v1\.2\.3/);
        assert.match(nodes['#roverFirmwareReleaseList'].innerHTML, /field ops/);
        assert.equal(nodes['#refreshFirmwarePage'].disabled, false);

        backend.roverFirmwareReleases = async () => ({releases: []});
        await loadRoverFirmwareReleases();
        assert.match(nodes['#roverFirmwareReleaseList'].innerHTML, /Hãy đồng bộ kho firmware/);
        backend.roverFirmwareReleases = async () => { throw new Error('release service offline'); };
        await loadRoverFirmwareReleases();
        assert.equal(nodes['#roverFirmwareReleaseCount'].textContent, 'Không tải được');
        assert.match(nodes['#roverFirmwareReleaseList'].innerHTML, /release service offline/);
    } finally {
        restoreBackend();
        restoreDocument();
    }
});

test('real management bindings report Rover firmware update success and failure', async () => {
    const handlers = {};
    const button = element({addEventListener(type, handler) { handlers[type] = handler; }});
    const status = element();
    const restoreDocument = installDocument({
        '#updateRoverFirmware': button, '#roverFirmwareStatus': status,
    });
    const restoreBackend = overrideBackend({
        updateRoverFirmware: async () => ({version: 'v1.2.3', command_id: 'ota-command'}),
        command: async (id) => { assert.equal(id, 'ota-command'); return {status: 'completed'}; },
    });
    const previousManaging = state.managingDeviceId;
    state.managingDeviceId = 'rover-1';
    try {
        bindManagement(async () => {});
        await handlers.click({currentTarget: button});
        assert.match(status.textContent, /xác nhận cài đặt v1\.2\.3/);
        backend.updateRoverFirmware = async () => { throw new Error('update rejected'); };
        await handlers.click({currentTarget: button});
        assert.equal(status.textContent, 'update rejected');
        assert.equal(button.disabled, false);
    } finally {
        state.managingDeviceId = previousManaging;
        restoreBackend();
        restoreDocument();
    }
});

test('real firmware page selects a Base 4G tab from its URL', async () => {
    const handlers = {};
    const makeTab = name => element({
        dataset: {firmwareTab: name}, classList: {toggle() {}}, setAttribute(key, value) { this[key] = value; },
        addEventListener(type, handler) { handlers[`${name}:${type}`] = handler; }, focus() { this.focused = true; },
    });
    const tab = makeTab('base4g');
    const roverTab = makeTab('rover');
    const panel = element({dataset: {firmwarePanel: 'base4g'}});
    const roverPanel = element({dataset: {firmwarePanel: 'rover'}});
    const nodes = {
        '#baseFirmwareReleaseList': element(), '#baseFirmwareReleaseCount': element(),
        '#roverFirmwareReleaseList': element(), '#roverFirmwareReleaseCount': element(),
        '#refreshFirmwarePage': element({setAttribute(name, value) { this[name] = value; }, removeAttribute(name) { delete this[name]; }}),
    };
    const previousLocation = globalThis.location;
    const previousHistory = globalThis.history;
    globalThis.location = {href: 'https://connect.example/management?firmware_target=base4g'};
    globalThis.history = {state: {}, replaceState(state, _title, url) { this.state = state; this.url = url; }};
    const restoreDocument = installDocument(nodes, selector => selector === '[data-firmware-tab]' ? [tab, roverTab] : [panel, roverPanel]);
    const release = {version: 'v3.0.2', size: 2048, is_latest: true, download_url: '/api/download/firmware.bin'};
    const restoreBackend = overrideBackend({
        baseFirmwareReleases: async () => ({releases: [release]}),
        firmwareDownloadUrl: name => `/api/download/${name}`,
        roverFirmwareReleases: async () => ({releases: []}),
    });
    try {
        await loadFirmwarePage();
        assert.equal(tab['aria-selected'], 'true');
        assert.equal(roverTab['aria-selected'], 'false');
        assert.equal(panel.hidden, false);
        assert.equal(roverPanel.hidden, true);
        assert.equal(nodes['#baseFirmwareReleaseCount'].textContent, '1 phiên bản');
        assert.doesNotMatch(nodes['#baseFirmwareReleaseList'].innerHTML, /bootloader\.bin/);
        assert.match(nodes['#baseFirmwareReleaseList'].innerHTML, /\/api\/download\/firmware\.bin/);
        assert.match(nodes['#baseFirmwareReleaseList'].innerHTML, /Tải firmware\.bin/);
        release.usb_bundle_url = '/api/firmware/releases/v3.0.2/usb.zip';
        await loadFirmwarePage();
        assert.match(nodes['#baseFirmwareReleaseList'].innerHTML, /Tải bộ nạp USB \(\.zip\)/);
        assert.match(nodes['#baseFirmwareReleaseList'].innerHTML, /\/api\/firmware\/releases\/v2\.4\.2\/usb\.zip/);

        bindManagement(async () => {});
        let prevented = false;
        handlers['base4g:keydown']({key: 'ArrowRight', preventDefault() { prevented = true; }});
        await new Promise(setImmediate);
        assert.equal(prevented, true);
        assert.equal(roverTab.focused, true);
        assert.equal(globalThis.history.state.view, 'firmware');
        assert.equal(nodes['#roverFirmwareReleaseCount'].textContent, '0 phiên bản');

        globalThis.location.href = 'https://connect.example/management';
        backend.roverFirmwareReleases = async () => { throw new Error('release service offline'); };
        await loadFirmwarePage();
        assert.equal(nodes['#roverFirmwareReleaseCount'].textContent, 'Không tải được');
        assert.match(nodes['#roverFirmwareReleaseList'].innerHTML, /release service offline/);
    } finally {
        if (previousLocation === undefined) delete globalThis.location;
        else globalThis.location = previousLocation;
        if (previousHistory === undefined) delete globalThis.history;
        else globalThis.history = previousHistory;
        restoreBackend();
        restoreDocument();
    }
});

test('real firmware upload bindings handle Rover and Base 4G releases', async () => {
    const handlers = {};
    const makeForm = selector => element({
        addEventListener(type, handler) { handlers[`${selector}:${type}`] = handler; },
        setAttribute() {}, removeAttribute() {}, reset() { this.wasReset = true; },
    });
    const nodes = {
        '#roverFirmwareForm': makeForm('rover'), '#uploadRoverFirmware': element(), '#roverFirmwareUploadStatus': element(),
        '#roverFirmwareFile': element({files: [{name: 'rover.bin'}]}), '#roverFirmwareVersion': element({value: 'v1.2.3'}),
        '#roverFirmwareReleaseList': element(), '#roverFirmwareReleaseCount': element(),
        '#baseFirmwareForm': makeForm('base'), '#uploadBaseFirmware': element(), '#baseFirmwareUploadStatus': element(),
        '#baseFirmwareFiles': element({files: [{name: 'custom-base.bin'}]}), '#baseFirmwareVersion': element({value: 'v3.0.2'}),
        '#baseFirmwareReleaseList': element(), '#baseFirmwareReleaseCount': element(),
    };
    class FormDataFake {
        values = new Map();
        files = [];
        set(key, value) { this.values.set(key, value); }
        append(key, value, filename) { this.files.push([key, value, filename]); }
    }
    const previousFormData = globalThis.FormData;
    globalThis.FormData = FormDataFake;
    const restoreDocument = installDocument(nodes);
    const restoreBackend = overrideBackend({
        uploadRoverFirmware: async data => ({firmware: {version: data.values.get('version')}}),
        uploadFirmware: async data => {
            assert.equal(data.files.length, 1);
            assert.equal(data.files[0][0], 'files');
            assert.equal(data.files[0][1].name, 'custom-base.bin');
            assert.equal(data.files[0][2], 'firmware.bin');
            return {firmware: {version: data.values.get('version')}, message: 'Base 4G released'};
        },
        roverFirmwareReleases: async () => ({releases: []}),
        baseFirmwareReleases: async () => ({releases: []}),
    });
    try {
        bindManagement(async () => {});
        await handlers['rover:submit']({preventDefault() {}, currentTarget: nodes['#roverFirmwareForm']});
        assert.equal(nodes['#roverFirmwareUploadStatus'].textContent.includes('v1.2.3'), true);
        assert.equal(nodes['#roverFirmwareForm'].wasReset, true);
        nodes['#roverFirmwareFile'].files = [];
        await handlers['rover:submit']({preventDefault() {}, currentTarget: nodes['#roverFirmwareForm']});
        assert.equal(nodes['#uploadRoverFirmware'].disabled, false);

        await handlers['base:submit']({preventDefault() {}, currentTarget: nodes['#baseFirmwareForm']});
        assert.equal(nodes['#baseFirmwareUploadStatus'].textContent, 'Base 4G released');
        assert.equal(nodes['#baseFirmwareForm'].wasReset, true);
        nodes['#baseFirmwareFiles'].files = [];
        await handlers['base:submit']({preventDefault() {}, currentTarget: nodes['#baseFirmwareForm']});
        assert.equal(nodes['#uploadBaseFirmware'].disabled, false);
        nodes['#baseFirmwareFiles'].files = [{name: 'custom-base.bin'}];
        backend.uploadFirmware = async () => { throw new Error('Base upload failed'); };
        await handlers['base:submit']({preventDefault() {}, currentTarget: nodes['#baseFirmwareForm']});
        assert.equal(nodes['#baseFirmwareUploadStatus'].textContent, 'Base upload failed');
    } finally {
        if (previousFormData === undefined) delete globalThis.FormData;
        else globalThis.FormData = previousFormData;
        restoreBackend();
        restoreDocument();
    }
});

test('real management actions create pairings, audit history and move or unbind devices', async () => {
    const handlers = {};
    const ids = [
        '#pairingError', '#pairingProgress', '#pairingName', '#pairingDeviceLabel', '#pairingRole', '#pairingPlacement',
        '#pairingGroupField', '#pairingNetwork', '#pairingGroup', '#pairingDialog', '#submitPiSetup', '#pairingForm',
        '#auditList', '#auditAction', '#manageDeviceGroup', '#manageDeviceDialog',
        '#manageDeviceError', '#moveDevice', '#unbindDevice',
    ];
    const nodes = Object.fromEntries(ids.map(id => [id, element({addEventListener(type, handler) { handlers[`${id}:${type}`] = handler; }} )]));
    for (const id of ['#pairingNetwork', '#pairingGroup', '#manageDeviceGroup']) nodes[id].append = () => {};
    nodes['#pairingNetwork'].value = 'workspace-1';
    nodes['#pairingGroup'].value = 'group-1';
    nodes['#manageDeviceGroup'].value = 'group-2';
    nodes['#pairingDialog'].showModal = () => { nodes['#pairingDialog'].opened = true; };
    nodes['#manageDeviceDialog'].close = () => { nodes['#manageDeviceDialog'].opened = false; };
    nodes['#pairingDialog'].close = () => { nodes['#pairingDialog'].opened = false; };
    nodes['#auditAction'].value = 'login & pairing';
    const restoreDocument = installDocument(nodes);
    const previousWindow = globalThis.window;
    globalThis.window = {confirm: () => true};
    const previousState = {devices: state.devices, user: state.user, networks: state.networks, groups: state.groups, networkId: state.networkId, groupId: state.groupId, managingDeviceId: state.managingDeviceId};
    state.user = {role: 'admin'};
    state.devices = [{id: 'pi-new', name: 'Pi A', mqtt_connected: true}];
    state.networks = [{id: 'workspace-1', name: 'Workspace'}];
    state.groups = [{id: 'group-1', name: 'North'}];
    state.networkId = 'workspace-1';
    state.groupId = 'group-1';
    state.managingDeviceId = 'rover-1';
    let auditQuery;
    let refreshes = 0;
    const restoreBackend = overrideBackend({
        groups: async id => ({groups: [{id: 'group-1', name: `${id} group`}]}),
        provisionDevice: async (id, payload) => {
            assert.equal(id, 'pi-new');
            assert.deepEqual(payload, {name: 'Pi A', device_type: 'environment_monitoring', network_id: 'workspace-1', group_id: 'group-1'});
            return {command_id: 'setup-1'};
        },
        command: async id => { assert.equal(id, 'setup-1'); return {status: 'completed'}; },
        auditEvents: async query => { auditQuery = query; return {events: [{action: '<login>', actor_email: 'ops@example.test'}]}; },
        placeDevice: async () => ({}), removeDevice: async () => ({}),
    });
    try {
        openPairing('pi-new');
        assert.equal(nodes['#pairingDialog'].opened, true);
        nodes['#pairingRole'].value = 'environment_monitoring';
        await loadPairingGroups();
        nodes['#pairingGroup'].value = 'group-1';
        await setupPi({preventDefault() {}}, async () => {});
        assert.equal(nodes['#pairingDialog'].opened, false);
        assert.equal(nodes['#submitPiSetup'].disabled, false);

        await loadAudit();
        assert.equal(auditQuery, '?limit=50&action=login%20%26%20pairing');
        assert.match(nodes['#auditList'].innerHTML, /&lt;login&gt;/);
        backend.auditEvents = async () => ({events: []});
        await loadAudit();
        assert.match(nodes['#auditList'].innerHTML, /Không có hoạt động phù hợp/);

        await moveDevice(async () => { refreshes++; });
        assert.equal(refreshes, 1);
        assert.equal(nodes['#manageDeviceDialog'].opened, false);
        await unbindDevice(async () => { refreshes++; });
        assert.equal(refreshes, 2);
    } finally {
        Object.assign(state, previousState);
        if (previousWindow === undefined) delete globalThis.window;
        else globalThis.window = previousWindow;
        restoreBackend();
        restoreDocument();
    }
});

test('Base release deletion confirms, refreshes history and restores controls on failure', async () => {
    let click;
    const list = element({addEventListener(type, handler) { if (type === 'click') click = handler; }});
    const status = element();
    const nodes = {'#baseFirmwareReleaseList': list, '#baseFirmwareReleaseCount': element(), '#baseFirmwareUploadStatus': status};
    const restoreDocument = installDocument(nodes);
    const previousWindow = globalThis.window;
    globalThis.window = {confirm: () => false};
    let removed;
    const restoreBackend = overrideBackend({
        baseFirmwareReleases: async () => ({releases: [
            {version: 'v1.0.0', size: 128, download_url: '/api/firmware/releases/v1.0.0/firmware.bin'},
        ]}),
        deleteBaseFirmwareRelease: async version => { removed = version; },
    });
    const button = {getAttribute: () => 'v2.0.0', disabled: false, textContent: 'Xóa'};
    const event = {target: {closest: () => button}};
    try {
        bindManagement(async () => {});
        await click({target: {closest: () => null}});
        await click(event);
        assert.equal(removed, undefined);
        window.confirm = () => true;
        await click(event);
        assert.equal(removed, 'v2.0.0');
        assert.match(list.innerHTML, /v1\.0\.0/);
        assert.doesNotMatch(list.innerHTML, /v2\.0\.0/);
        assert.equal(nodes['#baseFirmwareReleaseCount'].textContent, '1 phiên bản');
        await click(event); // Busy button cannot submit twice.
        button.disabled = false;
        backend.deleteBaseFirmwareRelease = async () => { throw new Error('Không thể xóa'); };
        await click(event);
        assert.equal(button.disabled, false);
        assert.equal(button.textContent, 'Xóa');
        assert.equal(status.hidden, false);
        assert.equal(status.textContent, 'Không thể xóa');
    } finally {
        restoreBackend(); restoreDocument();
        if (previousWindow === undefined) delete globalThis.window;
        else globalThis.window = previousWindow;
    }
});

test('Rover release deletion confirms, refreshes history and restores controls on failure', async () => {
    let click;
    const list = element({addEventListener(type, handler) { if (type === 'click') click = handler; }});
    const status = element();
    const nodes = {'#roverFirmwareReleaseList': list, '#roverFirmwareReleaseCount': element(), '#roverFirmwareUploadStatus': status};
    const restoreDocument = installDocument(nodes);
    const previousWindow = globalThis.window;
    globalThis.window = {confirm: () => false};
    let removed;
    const restoreBackend = overrideBackend({
        roverFirmwareReleases: async () => ({releases: [
            {version: 'v1.0.0', size: 128, download_url: '/api/firmware/releases/v1.0.0/firmware.bin'},
        ]}),
        deleteRoverFirmwareRelease: async version => { removed = version; },
    });
    const button = {getAttribute: () => 'v2.0.0', disabled: false, textContent: 'Xóa'};
    const event = {target: {closest: () => button}};
    try {
        bindManagement(async () => {});
        await click({target: {closest: () => null}});
        await click(event);
        assert.equal(removed, undefined);
        window.confirm = () => true;
        await click(event);
        assert.equal(removed, 'v2.0.0');
        assert.match(list.innerHTML, /v1\.0\.0/);
        assert.doesNotMatch(list.innerHTML, /v2\.0\.0/);
        assert.equal(nodes['#roverFirmwareReleaseCount'].textContent, '1 phiên bản');
        await click(event); // Busy button cannot submit twice.
        button.disabled = false;
        backend.deleteRoverFirmwareRelease = async () => { throw new Error('Không thể xóa'); };
        await click(event);
        assert.equal(button.disabled, false);
        assert.equal(button.textContent, 'Xóa');
        assert.equal(status.hidden, false);
        assert.equal(status.textContent, 'Không thể xóa');
    } finally {
        restoreBackend(); restoreDocument();
        if (previousWindow === undefined) delete globalThis.window;
        else globalThis.window = previousWindow;
    }
});

test('manual firmware sync checks GitHub for the active tab before refreshing its releases', async () => {
    const handlers = {};
    const button = element({addEventListener: (name, listener) => { handlers[name] = listener; }});
    const nodes = {
        '#refreshFirmwarePage': button,
        '#firmwareSyncStatus': element(),
        '#baseFirmwareReleaseList': element(),
        '#baseFirmwareReleaseCount': element(),
        '#roverFirmwareReleaseList': element(),
        '#roverFirmwareReleaseCount': element(),
    };
    const restoreDocument = installDocument(nodes);
    const oldLocation = globalThis.location;
    const calls = [];
    const restoreBackend = overrideBackend({
        syncFirmware: async target => {
            calls.push(target);
            assert.equal(button.disabled, true);
            if (target === 'rover') throw new Error('GitHub đang bận');
            return {updated: true};
        },
        baseFirmwareReleases: async () => { calls.push('base releases'); return {releases: []}; },
        roverFirmwareReleases: async () => { calls.push('rover releases'); return {releases: []}; },
    });
    try {
        bindManagement(async () => {});
        globalThis.location = new URL('https://connect.example/management?firmware_target=base4g#firmware');
        await handlers.click({currentTarget: button});
        assert.deepEqual(calls, ['base4g', 'base releases']);
        assert.match(nodes['#firmwareSyncStatus'].textContent, /Base 4G · Đã đồng bộ/);
        assert.equal(button.disabled, false);

        globalThis.location = new URL('https://connect.example/management#firmware');
        await handlers.click({currentTarget: button});
        assert.deepEqual(calls, ['base4g', 'base releases', 'rover']);
        assert.match(nodes['#firmwareSyncStatus'].textContent, /Rover Monitoring · GitHub đang bận/);
        assert.equal(button.disabled, false);
    } finally {
        globalThis.location = oldLocation;
        restoreBackend();
        restoreDocument();
    }
});
