import assert from 'node:assert/strict';
import test from 'node:test';
import { state } from '../aitogy.click/frontend/js/dashboard/state.js';

class MockElement {
    constructor(props = {}) {
        this.innerHTML = '';
        this.textContent = '';
        this.value = '';
        this.hidden = false;
        this.disabled = false;
        this.listeners = {};
        this.dataset = {};
        this.open = false;
        this.style = {};
        this.classList = {
            toggle: () => {},
            add: () => {},
            remove: () => {},
        };
        Object.assign(this, props);
    }
    addEventListener(type, fn) {
        this.listeners[type] = fn;
    }
    removeEventListener(type) {
        delete this.listeners[type];
    }
    setAttribute() {}
    removeAttribute() {}
    showModal() {
        this.open = true;
    }
    close() {
        this.open = false;
    }
    focus() {}
}

function mockDOM(ids = []) {
    const nodes = new Map(ids.map((id) => [id, new MockElement({ id })]));
    globalThis.localStorage = {
        getItem: () => null,
        setItem: () => {},
        removeItem: () => {},
    };
    globalThis.window = {
        confirm: () => true,
        location: { assign: () => {} },
        setTimeout,
        clearTimeout,
    };
    globalThis.document = {
        querySelector: (sel) => {
            if (sel.startsWith('#')) return nodes.get(sel.slice(1)) || null;
            return null;
        },
        querySelectorAll: () => [],
        addEventListener: () => {},
    };
    return (id) => nodes.get(id);
}

test('users-view components render proper structure', async () => {
    globalThis.React = {
        createElement: (type, props, ...children) => ({ type, props, children: children.flat() }),
    };

    const view = await import('../aitogy.click/frontend/js/dashboard/users-view.js');

    const header = view.UserAdministrationHeader();
    assert.equal(header.props.className, 'user-admin-header-card');

    const toolbar = view.UserTableToolbar();
    assert.equal(toolbar.props.className, 'user-table-toolbar');

    const table = view.UserTable();
    assert.equal(table.props.className, 'user-table-card');

    const addDialog = view.AddUserDialog();
    assert.equal(addDialog.props.id, 'addUserDialog');

    const editDialog = view.EditUserDialog();
    assert.equal(editDialog.props.id, 'editUserDialog');

    const page = view.UsersPage();
    assert.equal(page.props['data-view-panel'], 'users');
});

test('renderMemberRow renders owner, admin, and member states correctly', async () => {
    const { renderMemberRow, roleLabels } = await import('../aitogy.click/frontend/js/dashboard/users.js');

    assert.equal(roleLabels.owner, 'Chủ sở hữu');
    assert.equal(roleLabels.admin, 'Quản trị viên');

    const ownerHtml = renderMemberRow(
        { user_id: 'u1', username: 'boss', role: 'owner', display_name: 'Big Boss' },
        { role: 'owner' },
        0
    );
    assert.match(ownerHtml, /role-pill-admin/);
    assert.match(ownerHtml, /Big Boss/);
    assert.match(ownerHtml, /boss/);
    assert.doesNotMatch(ownerHtml, /data-remove-member/);

    const editableHtml = renderMemberRow(
        { user_id: 'u2', username: 'dev', role: 'member', display_name: 'Developer', sudo_allowed: true },
        { role: 'owner' },
        1
    );
    assert.match(editableHtml, /data-open-edit-member="u2"/);
    assert.match(editableHtml, /data-remove-member="u2"/);
    assert.match(editableHtml, /data-member-sudo="u2"/);
    assert.match(editableHtml, /checked/);

    const nonEditableHtml = renderMemberRow(
        { user_id: 'u3', username: 'guest', role: 'viewer', display_name: '' },
        { role: 'viewer' },
        2
    );
    assert.match(nonEditableHtml, /disabled/);
    assert.doesNotMatch(nonEditableHtml, /data-open-edit-member/);
    assert.doesNotMatch(nonEditableHtml, /data-remove-member/);
});

test('renderMembersTable filters by query, role, and status', async () => {
    const get = mockDOM(['memberList', 'userSearchInput', 'userRoleFilter', 'userStatusFilter']);
    const users = await import('../aitogy.click/frontend/js/dashboard/users.js');

    const memberList = get('memberList');
    const searchInput = get('userSearchInput');
    const roleFilter = get('userRoleFilter');
    const statusFilter = get('userStatusFilter');

    globalThis.fetch = async (url) => {
        if (url.includes('/members')) {
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    members: [
                        { user_id: 'u1', username: 'alice', display_name: 'Alice Wonder', role: 'admin' },
                        { user_id: 'u2', username: 'bob', display_name: 'Bob Ross', role: 'member' },
                        { user_id: 'u3', username: 'charlie', display_name: '', role: 'viewer' },
                    ],
                }),
            };
        }
        return { ok: true, status: 200, json: async () => ({ invitations: [] }) };
    };

    state.networks = [{ id: 'proj1', name: 'Project 1', role: 'owner' }];
    state.networkId = 'proj1';

    await users.loadUsers();
    assert.match(memberList.innerHTML, /alice/);
    assert.match(memberList.innerHTML, /bob/);
    assert.match(memberList.innerHTML, /charlie/);

    searchInput.value = 'Alice';
    users.renderMembersTable();
    assert.match(memberList.innerHTML, /alice/);
    assert.doesNotMatch(memberList.innerHTML, /Bob Ross/);

    searchInput.value = '';
    roleFilter.value = 'member';
    users.renderMembersTable();
    assert.match(memberList.innerHTML, /bob/);
    assert.doesNotMatch(memberList.innerHTML, /alice/);

    roleFilter.value = 'admin';
    users.renderMembersTable();
    assert.match(memberList.innerHTML, /alice/);

    roleFilter.value = '';
    statusFilter.value = 'pending';
    users.renderMembersTable();
    assert.match(memberList.innerHTML, /Không tìm thấy người dùng phù hợp/);

    statusFilter.value = '';
    searchInput.value = 'nonexistent-user-xyz';
    users.renderMembersTable();
    assert.match(memberList.innerHTML, /Không tìm thấy người dùng phù hợp/);
});

test('loadUsers handles unselected project and error states', async () => {
    const get = mockDOM(['memberList', 'pendingList', 'pendingSection', 'userProjectSelect']);
    const users = await import('../aitogy.click/frontend/js/dashboard/users.js');

    state.networkId = '';
    await users.loadUsers();
    assert.match(get('memberList').innerHTML, /Chọn một dự án để xem người dùng/);

    state.networkId = 'proj1';
    state.networks = [{ id: 'proj1', name: 'Project 1', role: 'owner' }];

    globalThis.fetch = async (url) => {
        if (url.includes('/members')) {
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    members: [{ user_id: 'u1', username: 'alice', display_name: 'Alice', role: 'admin' }],
                }),
            };
        }
        if (url.includes('/invitations')) {
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    invitations: [{ id: 'inv1', email: 'pending@example.com', role: 'viewer', expires_at: '2026-12-01' }],
                }),
            };
        }
        return { ok: true, status: 200, json: async () => ({}) };
    };

    await users.loadUsers();
    assert.equal(get('pendingSection').hidden, false);
    assert.match(get('pendingList').innerHTML, /pending@example.com/);

    globalThis.fetch = async () => {
        throw new Error('Network timeout');
    };
    await users.loadUsers();
    assert.match(get('memberList').innerHTML, /Network timeout/);
});

test('openEditUserModal populates dialog and opens modal', async () => {
    const get = mockDOM([
        'editUserDialog',
        'editUserTitle',
        'editUserTarget',
        'editMemberRoleSelect',
        'editMemberSudoCheckbox',
        'editMemberFixedBaseCheckbox',
        'editMemberMobileBaseCheckbox',
        'editMemberError',
    ]);
    const { openEditUserModal } = await import('../aitogy.click/frontend/js/dashboard/users.js');

    openEditUserModal('u10', 'john_doe', 'John Doe', 'member', true, true, false);

    const dialog = get('editUserDialog');
    assert.equal(dialog.open, true);
    assert.match(get('editUserTarget').textContent, /john_doe/);
    assert.equal(get('editMemberRoleSelect').value, 'member');
    assert.equal(get('editMemberRoleSelect').dataset.memberRole, 'u10');
    assert.equal(get('editMemberSudoCheckbox').checked, true);
    assert.equal(get('editMemberSudoCheckbox').dataset.memberSudo, 'u10');
    assert.equal(get('editMemberFixedBaseCheckbox').checked, true);
    assert.equal(get('editMemberMobileBaseCheckbox').checked, false);
});

test('bindUserManagement and handleUserActions manage user actions', async () => {
    const get = mockDOM([
        'openAddUser',
        'addUserDialog',
        'inviteMessage',
        'userSearchInput',
        'userRoleFilter',
        'userStatusFilter',
        'saveEditUserBtn',
        'editUserDialog',
        'editMemberRoleSelect',
        'editMemberSudoCheckbox',
        'editMemberFixedBaseCheckbox',
        'editMemberMobileBaseCheckbox',
        'editMemberError',
        'memberList',
        'pendingList',
        'userProjectSelect',
    ]);
    const users = await import('../aitogy.click/frontend/js/dashboard/users.js');

    users.bindUserManagement();

    get('openAddUser').listeners.click();
    assert.equal(get('addUserDialog').open, true);

    const requested = [];
    globalThis.fetch = async (url, options) => {
        requested.push({ url, options });
        return {
            ok: true,
            status: 200,
            json: async () => ({ members: [], invitations: [] }),
        };
    };

    state.networkId = 'proj1';
    state.networks = [{ id: 'proj1', name: 'Project 1', role: 'owner' }];
    get('editMemberRoleSelect').dataset.memberRole = 'user-55';
    get('editMemberRoleSelect').value = 'admin';
    get('editMemberSudoCheckbox').checked = false;

    await get('saveEditUserBtn').listeners.click();
    assert.equal(requested.length >= 2, true);
    assert.equal(get('editUserDialog').open, false);

    globalThis.window = {
        confirm: () => true,
        location: { assign: () => {} },
        setTimeout,
        clearTimeout,
    };

    const handledEdit = await users.handleUserActions({
        target: {
            closest: (sel) => (sel === '[data-open-edit-member]' ? {
                dataset: {
                    openEditMember: 'u88',
                    memberName: 'agent88',
                    memberDisplay: 'Agent 88',
                    memberRole: 'viewer',
                    memberSudo: 'false',
                },
            } : null),
        },
    });
    assert.equal(handledEdit, true);

    const handledRemove = await users.handleUserActions({
        target: {
            closest: (sel) => (sel === '[data-remove-member]' ? {
                dataset: { removeMember: 'u88' },
            } : null),
        },
    });
    assert.equal(handledRemove, true);
    assert.equal(requested.some((r) => r.options?.method === 'DELETE'), true);

    const handledCancel = await users.handleUserActions({
        target: {
            closest: (sel) => (sel === '[data-cancel-invite]' ? {
                dataset: { cancelInvite: 'inv-99' },
            } : null),
        },
    });
    assert.equal(handledCancel, true);

    const unhandled = await users.handleUserActions({
        target: { closest: () => null },
    });
    assert.equal(unhandled, false);
});
