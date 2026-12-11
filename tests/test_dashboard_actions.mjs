import {createBackend} from '../aitogy.click/frontend/js/api.js';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const management = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/management.js', import.meta.url), 'utf8')).replace(/^import .*;\r?\n/gm, '');
const admin = await readFile(new URL('../aitogy.click/frontend/js/dashboard/admin.js', import.meta.url), 'utf8');
const permission = admin.slice(admin.indexOf('export async function updateMemberPermission'), admin.indexOf('export function bindAdmin'));
let run = 0;
async function load(source, harness) {
    globalThis.actionHarness = {...harness, backend: createBackend(harness.api)};
    return import(`data:text/javascript;base64,${Buffer.from(`const {api, backend, state, $, waitForCommand, loadUsers} = globalThis.actionHarness;\n${source}\n// ${run++}`).toString('base64')}`);
}
function element(extra = {}) {
    return {textContent: '', value: '', hidden: true, disabled: false, classList: {}, setAttribute() {}, removeAttribute() {}, ...extra};
}

test('pairing command safely quotes token contents', async () => {
    const nodes = Object.fromEntries(['pairingNetwork', 'pairingGroup', 'createPairingToken', 'pairingError', 'pairingToken', 'pairingCommand', 'pairingResult'].map((id) => [`#${id}`, element()]));
    nodes['#pairingNetwork'].value = 'network';
    nodes['#pairingGroup'].value = 'group';
    const actions = await load(management, {state: {}, $: selector => nodes[selector], api: async () => ({token: "a'b"})});
    await actions.createPairing({preventDefault() {}});
    assert.ok(nodes['#pairingCommand'].value.includes("printf '%s\\n' 'a'\\''b' |"));
    assert.equal(nodes['#pairingResult'].hidden, false);
});

test('rename keeps the dialog open until ACK and blocks duplicate submissions', async () => {
    let confirm;
    const ack = new Promise(resolve => { confirm = resolve; });
    let posts = 0;
    let closed = false;
    const submit = element({textContent: 'Lưu thay đổi'});
    const input = element({value: 'New name'});
    const nodes = {
        '#manageDeviceName': input,
        '#manageRoverSection': element({hidden: true}),
        '#manageDeviceForm': element({querySelector: () => submit, querySelectorAll: () => [input, submit]}),
        '#manageDeviceDialog': element({close: () => { closed = true; }}),
        '#manageDeviceError': element(),
    };
    const actions = await load(management, {
        state: {managingDeviceId: 'pi'}, $: selector => nodes[selector],
        api: async (path, options) => options?.method === 'POST' ? (posts++, {command_id: 'one'}) : {device: {name: 'New name'}},
        waitForCommand: () => ack,
    });
    const first = actions.saveDeviceName({preventDefault() {}}, async () => {});
    await new Promise(setImmediate);
    assert.equal(closed, false);
    assert.equal(submit.disabled, true);
    await actions.saveDeviceName({preventDefault() {}}, async () => {});
    assert.equal(posts, 1);
    confirm();
    await first;
    assert.equal(closed, true);
    assert.equal(submit.disabled, false);
});

test('rename failure keeps the form available and reports an inline error', async () => {
    let closed = false;
    const submit = element({textContent: 'Lưu thay đổi'});
    const nodes = {
        '#manageDeviceName': element({value: 'New name'}),
        '#manageRoverSection': element({hidden: true}),
        '#manageDeviceForm': element({querySelector: () => submit, querySelectorAll: () => [submit]}),
        '#manageDeviceDialog': element({close: () => { closed = true; }}), '#manageDeviceError': element(),
    };
    const actions = await load(management, {state: {managingDeviceId: 'pi'}, $: selector => nodes[selector], api: async () => ({command_id: 'one'}), waitForCommand: async () => { throw new Error('Agent offline'); }});
    await actions.saveDeviceName({preventDefault() {}}, async () => {});
    assert.equal(closed, false);
    assert.equal(submit.disabled, false);
    assert.equal(nodes['#manageDeviceError'].textContent, 'Agent offline');
});

test('Rover management loads the complete editable NTRIP and WebSocket settings', async () => {
    const ids = ['manageRoverSection', 'unbindDevice', 'roverFirmwareStatus', 'manageDeviceTitle', 'manageDeviceName',
        'roverWebsocketUrl', 'roverNtripHost', 'roverNtripPort', 'roverNtripUsername', 'roverNtripMountpoint',
        'roverNtripPassword', 'roverNtripPasswordState'];
    const nodes = Object.fromEntries(ids.map(id => [`#${id}`, element({querySelectorAll: () => []})]));
    nodes['#manageRoverSection'].querySelectorAll = () => [];
    nodes['#manageDeviceGroup'] = element({append() {}});
    nodes['#manageDeviceDialog'] = element({showModal() { this.opened = true; }});
    const previousDocument = globalThis.document;
    globalThis.document = {createElement: () => element()};
    try {
        const actions = await load(management, {
            state: {groups: []}, $: selector => nodes[selector],
            api: async () => assert.fail('Rover API helpers should be used'),
        });
        globalThis.actionHarness.backend.device = async () => ({device: {device_type: 'rover_monitoring', name: 'Old name'}});
        globalThis.actionHarness.backend.roverNtrip = async () => ({
            name: 'Survey rover', websocket_base_url: 'wss://relay.example:443', host: 'caster.example.com',
            port: 2102, username: 'field-user', mountpoint: 'RTCM32', password_configured: true,
        });
        await actions.openManageDevice('rover-1');
        assert.equal(nodes['#manageRoverSection'].hidden, false);
        assert.equal(nodes['#unbindDevice'].hidden, true);
        assert.equal(nodes['#manageDeviceName'].value, 'Survey rover');
        assert.equal(nodes['#roverWebsocketUrl'].value, 'wss://relay.example:443');
        assert.equal(nodes['#roverNtripHost'].value, 'caster.example.com');
        assert.equal(nodes['#roverNtripPort'].value, 2102);
        assert.equal(nodes['#roverNtripUsername'].value, 'field-user');
        assert.equal(nodes['#roverNtripMountpoint'].value, 'RTCM32');
        assert.equal(nodes['#roverNtripPassword'].value, '');
        assert.match(nodes['#roverNtripPasswordState'].textContent, /đã được lưu/);
        assert.equal(nodes['#manageDeviceDialog'].opened, true);
    } finally {
        if (previousDocument === undefined) delete globalThis.document;
        else globalThis.document = previousDocument;
    }
});

test('Rover management saves all edited connection fields after command acknowledgement', async () => {
    let saved;
    let closed = false;
    const controls = Object.fromEntries([
        ['#manageDeviceName', element({value: '  Rover One  '})],
        ['#roverWebsocketUrl', element({value: ' wss://connect.aitogy.com:443 '})],
        ['#roverNtripHost', element({value: ' caster.example.com '})],
        ['#roverNtripPort', element({value: '2101'})],
        ['#roverNtripUsername', element({value: ' operator '})],
        ['#roverNtripPassword', element({value: 'secret'})],
        ['#roverNtripMountpoint', element({value: ' RTCM32 '})],
    ]);
    const button = element({textContent: 'Lưu cấu hình'});
    const form = element({querySelector: () => button, querySelectorAll: () => [...Object.values(controls), button], setAttribute() {}, removeAttribute() {}});
    const error = element();
    const dialog = element({close() { closed = true; }});
    const nodes = {...controls, '#manageRoverSection': element({hidden: false}), '#manageDeviceForm': form,
        '#manageDeviceError': error, '#manageDeviceDialog': dialog};
    const actions = await load(management, {
        state: {managingDeviceId: 'rover-1'}, $: selector => nodes[selector],
        api: async () => assert.fail('backend helper should be called'), waitForCommand: async id => assert.equal(id, 'cfg-1'),
    });
    globalThis.actionHarness.backend.saveRoverNtrip = async (deviceId, config) => {
        assert.equal(deviceId, 'rover-1');
        saved = config;
        return {command_id: 'cfg-1'};
    };
    await actions.saveDeviceName({preventDefault() {}}, async () => {});
    assert.deepEqual(saved, {
        name: 'Rover One', websocket_base_url: 'wss://connect.aitogy.com:443', host: 'caster.example.com',
        port: 2101, username: 'operator', password: 'secret', mountpoint: 'RTCM32',
    });
    assert.equal(closed, true);
    assert.equal(button.disabled, false);
});

for (const roleChange of [true, false]) {
    test(`failed ${roleChange ? 'role' : 'shell permission'} change restores the previous value`, async () => {
        const control = element({value: 'viewer', checked: false, defaultChecked: true, dataset: {memberRole: 'user', memberSudo: 'user'}, options: [{value: 'member', defaultSelected: true}], matches: selector => selector === (roleChange ? '[data-member-role]' : '[data-member-sudo]')});
        const message = element();
        const actions = await load(permission, {$: selector => selector === '#userProjectSelect' ? {value: 'network'} : message, api: async () => { throw new Error('Forbidden'); }, loadUsers: async () => assert.fail('must not treat failure as saved')});
        await actions.updateMemberPermission({target: control});
        assert.equal(roleChange ? control.value : control.checked, roleChange ? 'member' : true);
        assert.equal(control.disabled, false);
        assert.equal(message.hidden, false);
        assert.match(message.textContent, /Forbidden/);
    });
}
