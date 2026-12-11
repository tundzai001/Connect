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
