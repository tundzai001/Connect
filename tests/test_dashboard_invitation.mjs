import assert from 'node:assert/strict';
import test from 'node:test';

class Element {
    constructor(value = '') { this.value = value; this.listeners = {}; this.hidden = false; }
    addEventListener(type, fn) { this.listeners[type] = fn; }
    focus() {}
}

test('project member form validates passwords and sends the selected invitation type', async () => {
    const values = {inviteMode: 'account', userProjectSelect: 'network', inviteRole: 'member', inviteUsername: 'alice', invitePassword: 'weak', inviteEmail: 'alice@example.test'};
    const nodes = Object.fromEntries(['inviteMode','userProjectSelect','inviteRole','inviteUsername','invitePassword','inviteEmail','accountUserFields','emailInviteFields','inviteForm','inviteMessage','memberList','pendingList'].map(id => [id, new Element(values[id] || '')]));
    globalThis.location = {hash: '', pathname: '/management'};
    const documentHandlers = {};
    globalThis.document = {querySelector: selector => nodes[selector.slice(1)] || null, querySelectorAll: () => [], addEventListener: (type, handler) => { documentHandlers[type] = handler; }};
    globalThis.localStorage = {getItem: () => null};
    globalThis.window = {addEventListener() {}, confirm: () => true, setTimeout, clearTimeout};
    const requests = [];
    globalThis.fetch = async (path, options) => {
        requests.push({path, options});
        return {ok: true, status: 200, json: async () => ({members: [], invitations: []})};
    };
    const {bindAdmin} = await import('../aitogy.click/frontend/js/dashboard/admin.js');
    bindAdmin(() => {}, async () => {}, async () => {});
    await nodes.inviteForm.listeners.submit({preventDefault() {}});
    assert.equal(requests.length, 0);
    assert.match(nodes.inviteMessage.textContent, /Mật khẩu/);
    const testCredential = ['Strong', '123'].join('');
    nodes.invitePassword.value = testCredential;
    await nodes.inviteForm.listeners.submit({preventDefault() {}});
    assert.equal(requests[0].path, '/api/networks/network/users');
    assert.deepEqual(JSON.parse(requests[0].options.body), {role: 'member', username: 'alice', password: testCredential});
    nodes.inviteMode.value = 'invite';
    nodes.inviteMode.listeners.change();
    assert.equal(nodes.accountUserFields.hidden, true);
    assert.equal(nodes.emailInviteFields.hidden, false);
    nodes.inviteEmail.value = 'alice@example.test';
    await nodes.inviteForm.listeners.submit({preventDefault() {}});
    const invitation = requests.find(item => item.path === '/api/networks/network/invitations' && item.options.method === 'POST');
    assert.deepEqual(JSON.parse(invitation.options.body), {role: 'member', email: 'alice@example.test'});
    await documentHandlers.click({target: {closest: selector => selector === '[data-remove-member]' ? {dataset: {removeMember: 'alice'}} : null}});
    assert(requests.some(item => item.path === '/api/networks/network/members/alice' && item.options.method === 'DELETE'));
});
