import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8');
const actionsSource = source.slice(source.indexOf('function openRoverCreate()'), source.indexOf('function renderAccount(user)'));
let run = 0;

async function load({devices = [], backend = {}, waitForCommand = async () => {}, refresh = async () => {}} = {}) {
    const nodes = new Map();
    const element = (extra = {}) => ({
        value: '', textContent: '', hidden: true, disabled: false, open: false,
        classList: {add() {}, remove() {}}, setAttribute() {}, removeAttribute() {}, focus() {},
        showModal() { this.open = true; }, close() { this.open = false; },
        ...extra,
    });
    const $ = selector => {
        if (!nodes.has(selector)) nodes.set(selector, element());
        return nodes.get(selector);
    };
    const select = $('#roverCreateDevice');
    select.replaceChildren = (...items) => { select.options = [...items]; };
    select.add = option => select.options.push(option);
    const controls = ['#roverCreateDevice', '#roverCreateName', '#roverCreateWebsocket', '#roverCreateHost',
        '#roverCreatePort', '#roverCreateUsername', '#roverCreatePassword', '#roverCreateMountpoint', '#submitRoverCreate'];
    const form = $('#roverCreateForm');
    form.querySelectorAll = () => controls.map($);
    const harness = {state: {devices, user: {role: 'admin'}, monitorProject: 'project-1', networks: [{id: 'project-1', name: 'Mông Dương'}]}, backend, $, waitForCommand, refresh, crypto: {randomUUID: () => 'request-id'}};
    globalThis.roverFlowHarness = harness;
    globalThis.Option = class Option { constructor(text, value) { this.text = text; this.value = value; } };
    globalThis.window = {setTimeout: callback => { queueMicrotask(callback); }};
    const moduleSource = `const {state, backend, $, waitForCommand, refresh, crypto} = globalThis.roverFlowHarness;\nlet provisionBusy = false; let roverResetDeviceId = null;\n${actionsSource}\nexport {openRoverCreate, submitRoverCreate, openRoverReset, submitRoverReset}; // ${run++}`;
    const actions = await import(`data:text/javascript;base64,${Buffer.from(moduleSource).toString('base64')}`);
    return {nodes, $, form, ...actions};
}

test('Rover creation offers only connected unprovisioned Rover devices and saves NTRIP/WSS settings', async () => {
    const calls = [];
    let refreshed = 0;
    const ui = await load({
        devices: [
            {id: 'rover-mqtt', name: 'Rover MQTT', device_type: 'rover_monitoring', provisioned: false, mqtt_connected: true},
            {id: 'rover-ws', name: 'Rover WS', network_id: 'project-1', device_type: 'rover_monitoring', provisioned: false, websocket_connected: true},
            {id: 'other-project', device_type: 'rover_monitoring', network_id: 'project-2', mqtt_connected: true},
            {id: 'offline', device_type: 'rover_monitoring', provisioned: false},
            {id: 'base', device_type: 'fixed_base', provisioned: false, mqtt_connected: true},
            {id: 'done', device_type: 'rover_monitoring', provisioned: true, mqtt_connected: true},
        ],
        backend: {
            placeDevice: async (...args) => calls.push(['placement', ...args]),
            provisionDevice: async (...args) => { calls.push(['provision', ...args]); return {command_id: 'provision-1'}; },
            saveRoverNtrip: async (...args) => { calls.push(['config', ...args]); return {command_id: 'config-1'}; },
        },
        waitForCommand: async commandId => calls.push(['ack', commandId]),
        refresh: async () => { refreshed++; },
    });

    ui.openRoverCreate();
    assert.deepEqual(ui.$('#roverCreateDevice').options.map(option => option.value), ['', 'rover-mqtt', 'rover-ws']);
    assert.equal(ui.$('#submitRoverCreate').disabled, false);
    ui.$('#roverCreateDevice').value = 'rover-mqtt';
    ui.$('#roverCreateName').value = '  Rover A  ';
    ui.$('#roverCreateWebsocket').value = ' wss://connect.aitogy.com:443 ';
    ui.$('#roverCreateHost').value = ' caster.example.com ';
    ui.$('#roverCreatePort').value = '2101';
    ui.$('#roverCreateUsername').value = ' field-user ';
    ui.$('#roverCreatePassword').value = 'secret';
    ui.$('#roverCreateMountpoint').value = ' RTCM32 ';
    ui.$('#roverCreateVersion').value = '2.0';
    ui.$('#roverCreateDataHost').value = 'data.example.org';
    ui.$('#roverCreateDataTopic').value = 'field/gnss';
    ui.$('#roverCreateDataTls').value = 'tls';
    await ui.submitRoverCreate({preventDefault() {}, currentTarget: ui.form});

    assert.deepEqual(calls[0], ['placement', 'rover-mqtt', null, 'project-1']);
    assert.deepEqual(calls[1], ['provision', 'rover-mqtt', {
        name: 'Rover A', request_id: 'request-id', websocket_base_url: 'wss://connect.aitogy.com:443',
    }]);
    assert.deepEqual(calls[3], ['config', 'rover-mqtt', {
        name: 'Rover A', websocket_base_url: 'wss://connect.aitogy.com:443', host: 'caster.example.com',
        port: 2101, username: 'field-user', password: 'secret', mountpoint: 'RTCM32',
        ntrip_version: '2.0', data_host: 'data.example.org', data_port: 1883,
        data_username: '', data_password: '', data_topic: 'field/gnss', data_tls: true,
    }]);
    assert.deepEqual(calls.filter(call => call[0] === 'ack'), [['ack', 'provision-1'], ['ack', 'config-1']]);
    assert.match(ui.$('#roverCreateStatus').textContent, /Tạo Rover và lưu cấu hình thành công/);
    assert.equal(refreshed, 1);
    assert.equal(ui.$('#submitRoverCreate').disabled, false);
});

test('Rover creation reports provisioning failure and restores the form', async () => {
    const ui = await load({
        devices: [{id: 'rover-1', device_type: 'rover_monitoring', mqtt_connected: true, network_id: 'project-1'}],
        backend: {provisionDevice: async () => { throw new Error('Rover offline'); }},
    });
    ui.openRoverCreate();
    ui.$('#roverCreateDevice').value = 'rover-1';
    ui.$('#roverCreateName').value = 'Rover';
    const controls = ui.form.querySelectorAll();
    await ui.submitRoverCreate({preventDefault() {}, currentTarget: ui.form});
    assert.equal(ui.$('#roverCreateError').textContent, 'Rover offline');
    assert.equal(ui.$('#roverCreateError').hidden, false);
    assert.ok(controls.every(control => !control.disabled));
});

test('factory reset requires the exact serial and finalizes after Rover acknowledgement', async () => {
    const calls = [];
    const ui = await load({
        backend: {
            resetRover: async id => { calls.push(['reset', id]); return {command_id: 'reset-1'}; },
            finalizeRoverReset: async (...args) => { calls.push(['finalize', ...args]); },
        },
        waitForCommand: async id => calls.push(['ack', id]),
        refresh: async () => calls.push(['refresh']),
    });
    ui.openRoverReset('rover-9');
    assert.equal(ui.$('#roverResetId').textContent, 'rover-9');
    ui.$('#roverResetConfirm').value = 'wrong';
    await ui.submitRoverReset({preventDefault() {}, currentTarget: ui.$('#roverResetForm')});
    assert.equal(ui.$('#roverResetStatus').textContent, 'ID xác nhận không khớp.');
    assert.equal(calls.length, 0);

    ui.$('#roverResetConfirm').value = 'rover-9';
    await ui.submitRoverReset({preventDefault() {}, currentTarget: ui.$('#roverResetForm')});
    assert.deepEqual(calls, [['reset', 'rover-9'], ['ack', 'reset-1'], ['finalize', 'rover-9', 'reset-1'], ['refresh']]);
    assert.match(ui.$('#roverResetStatus').textContent, /Đã xác nhận reset/);
    assert.equal(ui.$('#confirmRoverReset').disabled, true);
});
