import { backend } from '../api.js';
import { $, escapeHtml, state } from './state.js';

export const roleLabels = {
    owner: 'Chủ sở hữu',
    admin: 'Quản trị viên',
    member: 'Điều phối viên',
    viewer: 'Người xem',
};

let currentMembers = [];
let currentProject = null;

export function renderMemberRow(member, project, index) {
    const owner = member.role === 'owner';
    const identity = member.username || member.email || member.user_id;
    const displayName = member.display_name || '';
    const initial = (identity || '?')[0].toUpperCase();
    const canEdit = project?.role === 'owner' || (project?.role === 'admin' && member.role === 'member');
    const disabled = canEdit ? '' : ' disabled';
    const rowId = index + 1;

    const roleKey = member.role || 'viewer';
    const viewerSelected = roleKey === 'viewer' ? ' selected' : '';
    const memberSelected = roleKey === 'member' ? ' selected' : '';
    const adminSelected = (roleKey === 'admin' || roleKey === 'owner') ? ' selected' : '';

    let roleHtml;
    if (owner) {
        roleHtml = '<span class="role-pill role-pill-admin">Quản trị</span>';
    } else {
        roleHtml = `<select class="member-role role-select-pill role-pill-${escapeHtml(roleKey)}" aria-label="Vai trò của ${escapeHtml(identity)}" data-member-role="${escapeHtml(member.user_id)}"${disabled}>
            <option value="admin"${adminSelected}>Quản trị</option>
            <option value="member"${memberSelected}>Điều phối viên</option>
            <option value="viewer"${viewerSelected}>Người xem</option>
        </select>`;
    }

    const statusHtml = `<span class="user-status-pill status-active">
        <span class="status-indicator-dot" aria-hidden="true"></span>
        <span>Đang hoạt động</span>
    </span>`;

    const checked = member.sudo_allowed ? ' checked' : '';
    const canFixed = member.can_manage_fixed_bases !== false;
    const canMobile = member.can_manage_mobile_bases !== false;
    const editBtn = canEdit ? `<button class="user-action-btn edit-btn" type="button" data-open-edit-member="${escapeHtml(member.user_id)}" data-member-name="${escapeHtml(identity)}" data-member-display="${escapeHtml(displayName)}" data-member-role="${escapeHtml(member.role)}" data-member-sudo="${Boolean(member.sudo_allowed)}" data-member-fixed-base="${canFixed}" data-member-mobile-base="${canMobile}" title="Chỉnh sửa người dùng" aria-label="Chỉnh sửa ${escapeHtml(identity)}"><i class="bi bi-pencil" aria-hidden="true"></i></button>` : '';
    const removeBtn = (canEdit && !owner) ? `<button class="user-action-btn delete-btn" type="button" data-remove-member="${escapeHtml(member.user_id)}" title="Xóa người dùng" aria-label="Xóa ${escapeHtml(identity)}"><i class="bi bi-trash3" aria-hidden="true"></i></button>` : '';
    const sudoInput = owner ? '' : `<input type="checkbox" class="sr-only" aria-label="Cho phép shell đặc quyền" data-member-sudo="${escapeHtml(member.user_id)}"${checked}${disabled}>`;

    return `<tr class="user-table-row">
        <td class="col-id">${rowId}</td>
        <td class="col-username">
            <div class="user-identity-cell">
                <span class="user-avatar-circle">${escapeHtml(initial)}</span>
                <strong class="user-login-name">${escapeHtml(identity)}</strong>
            </div>
        </td>
        <td class="col-fullname">
            <span class="user-fullname-text">${escapeHtml(displayName || '—')}</span>
        </td>
        <td class="col-role">${roleHtml}</td>
        <td class="col-status">${statusHtml}</td>
        <td class="col-actions">
            <div class="user-row-actions">${editBtn}${removeBtn}${sudoInput}</div>
        </td>
    </tr>`;
}

export function renderMembersTable() {
    const memberList = $('#memberList');
    if (!memberList) return;
    const query = $('#userSearchInput')?.value?.trim().toLowerCase() || '';
    const roleFilter = $('#userRoleFilter')?.value || '';
    const statusFilter = $('#userStatusFilter')?.value || '';

    let filtered = currentMembers;
    if (query) {
        filtered = filtered.filter((m) => {
            const identity = (m.username || m.email || m.user_id || '').toLowerCase();
            const displayName = (m.display_name || '').toLowerCase();
            const roleName = (roleLabels[m.role] || m.role || '').toLowerCase();
            return identity.includes(query) || displayName.includes(query) || roleName.includes(query);
        });
    }
    if (roleFilter) {
        if (roleFilter === 'admin') {
            filtered = filtered.filter((m) => m.role === 'admin' || m.role === 'owner');
        } else {
            filtered = filtered.filter((m) => m.role === roleFilter);
        }
    }
    if (statusFilter === 'pending') {
        filtered = [];
    }

    if (!filtered.length) {
        memberList.innerHTML = '<tr class="empty-row"><td colspan="6" class="empty-state">Không tìm thấy người dùng phù hợp.</td></tr>';
        return;
    }
    memberList.innerHTML = filtered.map((member, index) => renderMemberRow(member, currentProject, index)).join('');
}

export async function loadUsers() {
    const projectId = $('#userProjectSelect')?.value || state.networkId;
    const memberList = $('#memberList');
    const pendingList = $('#pendingList');
    if (!projectId) {
        if (memberList) memberList.innerHTML = '<tr class="empty-row"><td colspan="6" class="empty-state">Chọn một dự án để xem người dùng.</td></tr>';
        if (pendingList) pendingList.innerHTML = '';
        return;
    }
    const project = state.networks.find((item) => item.id === projectId);
    currentProject = project;
    if (memberList) memberList.innerHTML = '<tr class="empty-row"><td colspan="6" class="empty-state">Đang tải người dùng…</td></tr>';
    try {
        const [members, invitations] = await Promise.all([backend.members(projectId), backend.invitations(projectId)]);
        currentMembers = members.members || [];
        renderMembersTable();
        const pending = invitations.invitations || [];
        const pendingSection = $('#pendingSection');
        if (pendingSection) pendingSection.hidden = !pending.length;
        if (pendingList) {
            const pendingRows = pending.map((item) => `<div class="pending-item"><span><strong>${escapeHtml(item.email)}</strong><small>${escapeHtml(roleLabels[item.role] || item.role)} · hết hạn ${escapeHtml(item.expires_at || '')}</small></span><button class="text-button danger-text" type="button" data-cancel-invite="${escapeHtml(item.id)}">Hủy</button></div>`).join('');
            pendingList.innerHTML = pending.length ? `<h3>Lời mời đang chờ</h3>${pendingRows}` : '';
        }
    } catch (error) {
        if (memberList) memberList.innerHTML = `<tr class="empty-row"><td colspan="6" class="empty-state feature-error">${escapeHtml(error.message)}</td></tr>`;
        if (pendingList) pendingList.innerHTML = '';
    }
}

export function openEditUserModal(userId, name, displayName, role, sudo, fixedBase = true, mobileBase = true) {
    const dialog = $('#editUserDialog');
    if (!dialog) return;
    const title = $('#editUserTitle');
    const target = $('#editUserTarget');
    const roleSelect = $('#editMemberRoleSelect');
    const sudoCheckbox = $('#editMemberSudoCheckbox');
    const fixedCheckbox = $('#editMemberFixedBaseCheckbox');
    const mobileCheckbox = $('#editMemberMobileBaseCheckbox');
    const error = $('#editMemberError');
    if (title) title.textContent = 'Chỉnh sửa người dùng';
    if (target) {
        target.textContent = displayName ? `${name} · ${displayName}` : name;
    }
    if (roleSelect) {
        roleSelect.value = role || 'viewer';
        roleSelect.dataset.memberRole = userId;
    }
    if (sudoCheckbox) {
        sudoCheckbox.checked = Boolean(sudo);
        sudoCheckbox.dataset.memberSudo = userId;
    }
    if (fixedCheckbox) fixedCheckbox.checked = Boolean(fixedBase);
    if (mobileCheckbox) mobileCheckbox.checked = Boolean(mobileBase);
    if (error) error.hidden = true;
    dialog.showModal();
}

export function bindUserManagement() {
    $('#openAddUser')?.addEventListener('click', () => {
        const msg = $('#inviteMessage');
        if (msg) msg.hidden = true;
        $('#addUserDialog')?.showModal();
    });
    $('#userSearchInput')?.addEventListener('input', renderMembersTable);
    $('#userRoleFilter')?.addEventListener('change', renderMembersTable);
    $('#userStatusFilter')?.addEventListener('change', renderMembersTable);
    $('#saveEditUserBtn')?.addEventListener('click', async () => {
        const dialog = $('#editUserDialog');
        const roleSelect = $('#editMemberRoleSelect');
        const sudoCheckbox = $('#editMemberSudoCheckbox');
        const fixedCheckbox = $('#editMemberFixedBaseCheckbox');
        const mobileCheckbox = $('#editMemberMobileBaseCheckbox');
        const userId = roleSelect?.dataset.memberRole || sudoCheckbox?.dataset.memberSudo;
        const projectId = $('#userProjectSelect')?.value || state.networkId;
        if (!userId || !projectId) {
            dialog?.close();
            return;
        }
        const error = $('#editMemberError');
        try {
            if (roleSelect) {
                const extra = {};
                if (fixedCheckbox) extra.can_manage_fixed_bases = fixedCheckbox.checked;
                if (mobileCheckbox) extra.can_manage_mobile_bases = mobileCheckbox.checked;
                await backend.updateMember(projectId, userId, false, true, roleSelect.value, extra);
            }
            if (sudoCheckbox) {
                await backend.updateMember(projectId, userId, true, false, sudoCheckbox.checked);
            }
            dialog?.close();
            await loadUsers();
        } catch (err) {
            if (error) {
                error.textContent = `Lỗi: ${err.message}`;
                error.hidden = false;
            }
        }
    });
}

export async function handleUserActions(event) {
    const editTarget = event.target.closest('[data-open-edit-member]');
    if (editTarget) {
        const userId = editTarget.dataset.openEditMember;
        const name = editTarget.dataset.memberName;
        const displayName = editTarget.dataset.memberDisplay;
        const role = editTarget.dataset.memberRole;
        const sudo = editTarget.dataset.memberSudo === 'true';
        const fixedBase = editTarget.dataset.memberFixedBase !== 'false';
        const mobileBase = editTarget.dataset.memberMobileBase !== 'false';
        openEditUserModal(userId, name, displayName, role, sudo, fixedBase, mobileBase);
        return true;
    }
    const remove = event.target.closest('[data-remove-member]');
    if (remove && window.confirm('Xóa người dùng này khỏi dự án?')) {
        const projectId = $('#userProjectSelect')?.value || state.networkId;
        await backend.removeMember(projectId, remove.dataset.removeMember);
        await loadUsers();
        return true;
    }
    const cancel = event.target.closest('[data-cancel-invite]');
    if (cancel && window.confirm('Hủy lời mời này?')) {
        const projectId = $('#userProjectSelect')?.value || state.networkId;
        await backend.cancelInvitation(projectId, cancel.dataset.cancelInvite);
        await loadUsers();
        return true;
    }
    return false;
}
