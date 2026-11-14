import { api } from './api.js';
import { $, escapeHtml, state } from './state.js';
import { loadGroups } from './workspace.js';

const roleLabels = {owner: 'Chủ sở hữu', admin: 'Quản trị viên', member: 'Thành viên', viewer: 'Chỉ xem'};
let activeProjectId = location.hash.startsWith('#projects/') ? decodeURIComponent(location.hash.slice('#projects/'.length)) : '';
let editingProjectId = '';
let editingClusterId = '';

const canManageProject = (project) => ['owner', 'admin'].includes(project?.role);

function projectFromId(projectId) {
    return state.networks.find((item) => item.id === projectId);
}

function projectOptions() {
    const select = $('#userProjectSelect');
    if (!select) return;
    const selected = select.value || state.networkId;
    select.innerHTML = '<option value="">Chọn một dự án</option>' + state.networks.map((project) => `<option value="${escapeHtml(project.id)}">${escapeHtml(project.name)}</option>`).join('');
    select.value = state.networks.some((item) => item.id === selected) ? selected : '';
}

function renderProjects() {
    const list = $('#projectList');
    if (!list) return;
    list.innerHTML = state.networks.length ? state.networks.map((project) => {
        const canManage = canManageProject(project);
        const projectName = escapeHtml(project.name);
        return `<article class="project-item">
            <button class="project-main-action" type="button" data-project-id="${escapeHtml(project.id)}" aria-label="Mở dự án ${projectName}">
                <span class="project-item-icon"><i class="bi bi-folder2-open" aria-hidden="true"></i></span>
                <span class="project-item-copy"><strong>${projectName}</strong><small>${escapeHtml(roleLabels[project.role] || project.role || 'Chỉ xem')}</small></span>
                <span class="count-badge">${Number(project.group_count || 0)} cụm</span>
                <i class="bi bi-chevron-right project-chevron" aria-hidden="true"></i>
            </button>
            <span class="project-actions" role="group" aria-label="Thao tác dự án ${projectName}">
                ${canManage ? `<button class="project-action-button" type="button" data-quick-add-cluster="${escapeHtml(project.id)}"><i class="bi bi-plus-lg" aria-hidden="true"></i><span>Thêm cụm</span></button>
                <button class="project-action-button" type="button" data-project-settings="${escapeHtml(project.id)}"><i class="bi bi-gear" aria-hidden="true"></i><span>Cài đặt</span></button>` : ''}
            </span>
        </article>`;
    }).join('') : '<p class="empty-state">Chưa có dự án. Hãy tạo dự án đầu tiên để bắt đầu.</p>';
    $('#projectCount').textContent = `${state.networks.length} dự án`;

    const project = projectFromId(activeProjectId);
    if (!project) activeProjectId = '';
    $('#projectListPanel').hidden = Boolean(project);
    $('#projectDetailPanel').hidden = !project;
    if (!project) {
        projectOptions();
        return;
    }

    $('#selectedProjectName').textContent = project.name;
    $('#selectedProjectMeta').textContent = `${roleLabels[project.role] || project.role || 'Chỉ xem'} · ${project.group_count || 0} cụm`;
    $('#clusterForm').hidden = !canManageProject(project);
    $('#openProjectSettings').hidden = !canManageProject(project);
    const clusters = $('#clusterList');
    clusters.innerHTML = state.groups.length ? state.groups.map((group) => `
        <article class="cluster-item">
            <span class="cluster-icon"><i class="bi bi-diagram-3" aria-hidden="true"></i></span>
            <span class="cluster-copy"><strong>${escapeHtml(group.name)}</strong><small>${Number(group.device_count || 0)} trạm</small></span>
            <span class="cluster-actions">
                <button class="secondary-button cluster-open-button" type="button" data-open-cluster="${escapeHtml(group.id)}">Xem trạm<i class="bi bi-arrow-right" aria-hidden="true"></i></button>
                ${canManageProject(project) ? `<button class="cluster-settings-button" type="button" data-cluster-settings="${escapeHtml(group.id)}" aria-label="Cài đặt cụm ${escapeHtml(group.name)}"><i class="bi bi-three-dots" aria-hidden="true"></i></button>` : ''}
            </span>
        </article>`).join('') : '<p class="empty-state">Chưa có cụm nào trong dự án này. Hãy tạo cụm đầu tiên.</p>';
    projectOptions();
}

async function selectProject(projectId, {pushHistory = true, focusCluster = false} = {}) {
    if (!projectFromId(projectId)) return;
    activeProjectId = projectId;
    state.networkId = projectId;
    state.groupId = '';
    const networkFilter = $('#networkFilter');
    if (networkFilter) networkFilter.value = projectId;
    await loadGroups(projectId);
    if (pushHistory && location.pathname === '/management') history.pushState({view: 'projects', projectId}, '', `/management#projects/${encodeURIComponent(projectId)}`);
    renderProjects();
    if (focusCluster) window.requestAnimationFrame(() => $('#clusterName')?.focus());
}

function showProjectList(pushHistory = true) {
    activeProjectId = '';
    editingProjectId = '';
    editingClusterId = '';
    if (pushHistory && location.pathname === '/management') history.pushState({view: 'projects'}, '', '/management#projects');
    renderProjects();
}

function openProjectSettings(projectId = activeProjectId) {
    const project = projectFromId(projectId);
    if (!canManageProject(project)) return;
    editingProjectId = projectId;
    $('#projectSettingsName').value = project.name;
    $('#projectSettingsError').hidden = true;
    $('#deleteProject').hidden = project.role !== 'owner';
    $('#projectSettingsDialog').showModal();
    $('#projectSettingsName').focus();
}

function openClusterSettings(groupId) {
    const group = state.groups.find((item) => item.id === groupId);
    const project = projectFromId(activeProjectId);
    if (!group || !canManageProject(project)) return;
    editingClusterId = groupId;
    $('#clusterSettingsName').value = group.name;
    $('#clusterSettingsError').hidden = true;
    $('#clusterSettingsDialog').showModal();
    $('#clusterSettingsName').focus();
}

function memberRow(member, project) {
    const owner = member.role === 'owner';
    const identity = member.username || member.email || member.user_id;
    const secondary = member.email && member.email !== identity ? member.email : member.user_id;
    const canEdit = project?.role === 'owner' || (project?.role === 'admin' && member.role === 'member');
    const disabled = canEdit ? '' : ' disabled';
    const viewerSelected = member.role === 'viewer' ? ' selected' : '';
    const memberSelected = member.role === 'member' ? ' selected' : '';
    const adminSelected = member.role === 'admin' ? ' selected' : '';
    const role = owner ? '<span class="role-badge">Chủ sở hữu</span>' : `<select class="member-role" aria-label="Vai trò của ${escapeHtml(identity)}" data-member-role="${escapeHtml(member.user_id)}"${disabled}><option value="viewer"${viewerSelected}>Chỉ xem</option><option value="member"${memberSelected}>Thành viên</option><option value="admin"${adminSelected}>Quản trị viên</option></select>`;
    const checked = member.sudo_allowed ? ' checked' : '';
    const remove = canEdit ? `<button class="text-button danger-text" type="button" data-remove-member="${escapeHtml(member.user_id)}">Xóa</button>` : '';
    const controls = owner ? '' : `<label class="sudo-toggle"><input type="checkbox" aria-label="Cho phép shell đặc quyền" data-member-sudo="${escapeHtml(member.user_id)}"${checked}${disabled}> Shell đặc quyền</label>${remove}`;
    return `<div class="member-item"><span class="member-avatar">${escapeHtml((identity || '?')[0].toUpperCase())}</span><span class="member-identity"><strong>${escapeHtml(identity)}</strong><small>${escapeHtml(secondary)}</small></span><span class="member-controls">${role}${controls}</span></div>`;
}

export async function loadUsers() {
    const projectId = $('#userProjectSelect')?.value || state.networkId;
    const memberList = $('#memberList');
    const pendingList = $('#pendingList');
    if (!projectId) {
        memberList.innerHTML = '<p class="empty-state">Chọn dự án để xem thành viên.</p>';
        pendingList.innerHTML = '';
        return;
    }
    const project = state.networks.find((item) => item.id === projectId);
    memberList.innerHTML = '<p class="empty-state">Đang tải thành viên…</p>';
    try {
        const [members, invitations] = await Promise.all([api(`/api/networks/${encodeURIComponent(projectId)}/members`), api(`/api/networks/${encodeURIComponent(projectId)}/invitations`)]);
        memberList.innerHTML = (members.members || []).map((member) => memberRow(member, project)).join('') || '<p class="empty-state">Chưa tìm thấy thành viên.</p>';
        const pending = invitations.invitations || [];
        const pendingRows = pending.map((item) => `<div class="pending-item"><span><strong>${escapeHtml(item.email)}</strong><small>${escapeHtml(roleLabels[item.role] || item.role)} · hết hạn ${escapeHtml(item.expires_at || '')}</small></span><button class="text-button danger-text" type="button" data-cancel-invite="${escapeHtml(item.id)}">Hủy</button></div>`).join('');
        pendingList.innerHTML = pending.length ? `<h3>Lời mời đang chờ</h3>${pendingRows}` : '';
    } catch (error) {
        memberList.innerHTML = `<p class="feature-error">${escapeHtml(error.message)}</p>`;
        pendingList.innerHTML = '';
    }
}

function switchView(view) {
    document.querySelectorAll('[data-view-panel]').forEach((panel) => {
        const match = panel.dataset.viewPanel === view;
        panel.hidden = !match;
        panel.classList.toggle('is-active', match);
    });
    document.querySelectorAll('[data-view]').forEach((button) => button.classList.toggle('is-active', button.dataset.view === view));
    document.querySelectorAll('.dashboard-nav .nav-button').forEach((link) => {
        const href = link.getAttribute('href') || link.dataset.navHref;
        const isActive = (view === 'overview' && href === '/dashboard') ||
                         (view === 'devices' && href === '/devices') ||
                         (['projects', 'users', 'audit'].includes(view) && href === '/management');
        link.classList.toggle('is-active', isActive);
        if (isActive) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
    });
    const label = {overview: 'Dashboard', devices: 'Thiết bị', projects: 'Dự án', users: 'Người dùng', audit: 'Nhật ký'}[view] || 'Dashboard';
    if ($('#managementBreadcrumb')) $('#managementBreadcrumb').textContent = label;
    state.managementView = view;
}

const viewForPath = {'/dashboard': 'overview', '/devices': 'devices', '/management': 'projects', '/': 'overview'};

export async function navigateView(view, loadAudit) {
    const valid = ['overview', 'devices', 'projects', 'users', 'audit'];
    const next = valid.includes(view) ? view : 'overview';
    switchView(next);
    const pathMap = {
        overview: '/dashboard',
        devices: '/devices',
        projects: '/management',
        users: '/management#users',
        audit: '/management#audit',
    };
    if (pathMap[next] && location.pathname !== pathMap[next]) {
        history.pushState({view: next}, '', pathMap[next]);
    }
    if (next === 'audit' && loadAudit) await loadAudit();
    if (next === 'users') await loadUsers();
}

export async function setInitialView(loadAudit) {
    const hash = location.hash.replace(/^#/, '').replace(/^tab=/, '').replace(/^tab-/, '');
    const managementView = ['projects', 'users', 'audit'].includes(hash) ? hash : 'projects';
    const view = location.pathname === '/management' ? managementView : (viewForPath[location.pathname] || 'overview');
    switchView(view);
    if (view === 'audit' && loadAudit) await loadAudit();
    if (view === 'users') await loadUsers();
}

window.addEventListener('popstate', (e) => {
    const targetView = e.state?.view || viewForPath[location.pathname] || 'overview';
    const isManagementRoute = location.pathname === '/management';
    const isManagementView = ['projects', 'users', 'audit'].includes(targetView);
    if (isManagementRoute !== isManagementView) {
        window.location.reload();
        return;
    }
    switchView(targetView);
});

export function renderAdminWorkspace() {
    renderProjects();
    projectOptions();
}

export async function updateMemberPermission(event) {
    const control = event.target;
    const roleChange = control.matches('[data-member-role]');
    const shellChange = control.matches('[data-member-sudo]');
    if ((!roleChange && !shellChange) || control.disabled) return;
    const projectId = $('#userProjectSelect')?.value;
    if (!projectId) return;
    const previous = roleChange
        ? [...control.options].find(option => option.defaultSelected)?.value
        : control.defaultChecked;
    let message = $('#memberError');
    if (!message) {
        message = document.createElement('p');
        message.id = 'memberError';
        message.className = 'form-message';
        message.setAttribute('role', 'alert');
        $('#memberList').before(message);
    }
    message.hidden = true;
    control.removeAttribute('aria-invalid');
    control.removeAttribute('aria-describedby');
    control.disabled = true;
    control.setAttribute('aria-busy', 'true');
    let saved = false;
    try {
        const userId = roleChange ? control.dataset.memberRole : control.dataset.memberSudo;
        await api(`/api/networks/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}${shellChange ? '/sudo' : ''}`, {
            method: roleChange ? 'PATCH' : 'PUT',
            body: JSON.stringify(roleChange ? {role: control.value} : {allowed: control.checked}),
        });
        saved = true;
    } catch (error) {
        if (roleChange) control.value = previous;
        else control.checked = previous;
        control.setAttribute('aria-invalid', 'true');
        control.setAttribute('aria-describedby', 'memberError');
        message.textContent = `Không lưu được quyền: ${error.message}`;
        message.hidden = false;
    } finally {
        control.disabled = false;
        control.removeAttribute('aria-busy');
    }
    if (saved) await loadUsers();
}

function bindInvitationMode() {
    const passwordRules = (password) => ({
        length: password.length >= 8,
        lower: /[a-z]/.test(password),
        upper: /[A-Z]/.test(password),
        digit: /\d/.test(password),
    });
    const updatePasswordRequirements = () => {
        const rules = passwordRules($('#invitePassword')?.value || '');
        document.querySelectorAll('[data-password-rule]').forEach((item) => {
            const complete = rules[item.dataset.passwordRule];
            item.classList.toggle('is-met', complete);
            item.setAttribute('aria-label', `${item.textContent}: ${complete ? 'đã đạt' : 'chưa đạt'}`);
        });
        return Object.values(rules).every(Boolean);
    };
    const syncAddMode = () => {
        const invite = $('#inviteMode')?.value === 'invite';
        const accountFields = $('#accountUserFields');
        const emailFields = $('#emailInviteFields');
        const username = $('#inviteUsername');
        const password = $('#invitePassword');
        const email = $('#inviteEmail');
        if (accountFields) accountFields.hidden = invite;
        if (emailFields) emailFields.hidden = !invite;
        if (username) username.required = !invite;
        if (password) password.required = !invite;
        if (email) email.required = invite;
        updatePasswordRequirements();
    };
    $('#inviteMode')?.addEventListener('change', syncAddMode);
    $('#invitePassword')?.addEventListener('input', updatePasswordRequirements);
    syncAddMode();
    return updatePasswordRequirements;
}

function bindInvitationSubmit(updatePasswordRequirements) {
    $('#inviteForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const message = $('#inviteMessage');
        const projectId = $('#userProjectSelect').value;
        if (!projectId) { message.textContent = 'Hãy chọn dự án trước.'; message.hidden = false; return; }
        try {
        const invite = $('#inviteMode')?.value === 'invite';
            const payload = {role: $('#inviteRole').value};
            if (invite) {
            payload.email = $('#inviteEmail')?.value.trim() || '';
        } else {
            payload.username = $('#inviteUsername')?.value.trim() || '';
            payload.password = $('#invitePassword')?.value || '';
                if (!updatePasswordRequirements()) {
                    message.textContent = 'Mật khẩu chưa đủ yêu cầu hiển thị.';
                    message.hidden = false;
                    $('#invitePassword').focus();
                    return;
                }
            }
            await api(`/api/networks/${encodeURIComponent(projectId)}/${invite ? 'invitations' : 'users'}`, {method: 'POST', body: JSON.stringify(payload)});
            $('#inviteUsername').value = '';
            $('#inviteEmail').value = '';
            $('#invitePassword').value = '';
            message.textContent = invite ? 'Đã tạo lời mời. Người nhận cần có tài khoản gắn với email này để chấp nhận.' : 'Đã tạo tài khoản và thêm vào dự án.';
            message.hidden = false;
            await loadUsers();
        } catch (error) { message.textContent = error.message; message.hidden = false; }
    });
}

export function bindAdmin(_refreshDevices, reloadWorkspace, loadAudit) {
    document.addEventListener('click', async (event) => {
        const nav = event.target.closest('[data-view]');
        if (nav) {
            if (nav.dataset.view === 'projects') showProjectList(false);
            await navigateView(nav.dataset.view, loadAudit);
        }
        const quickAdd = event.target.closest('[data-quick-add-cluster]');
        if (quickAdd) await selectProject(quickAdd.dataset.quickAddCluster, {focusCluster: true});
        const projectSettings = event.target.closest('[data-project-settings]');
        if (projectSettings) openProjectSettings(projectSettings.dataset.projectSettings);
        const project = event.target.closest('[data-project-id]');
        if (project) await selectProject(project.dataset.projectId);
        if (event.target.closest('#backToProjects')) showProjectList();
        if (event.target.closest('#openProjectSettings')) openProjectSettings();
        const clusterSettings = event.target.closest('[data-cluster-settings]');
        if (clusterSettings) openClusterSettings(clusterSettings.dataset.clusterSettings);
        const cluster = event.target.closest('[data-open-cluster]');
        if (cluster) {
            state.groupId = cluster.dataset.openCluster;
            const params = new URLSearchParams({group_id: state.groupId});
            if (state.networkId) params.set('network_id', state.networkId);
            window.location.assign(`/dashboard?${params}`);
        }
        const remove = event.target.closest('[data-remove-member]');
        if (remove && window.confirm('Xóa người dùng này khỏi dự án?')) {
            await api(`/api/networks/${encodeURIComponent($('#userProjectSelect').value)}/members/${encodeURIComponent(remove.dataset.removeMember)}`, {method: 'DELETE'});
            await loadUsers();
        }
        const cancel = event.target.closest('[data-cancel-invite]');
        if (cancel && window.confirm('Hủy lời mời này?')) {
            await api(`/api/networks/${encodeURIComponent($('#userProjectSelect').value)}/invitations/${encodeURIComponent(cancel.dataset.cancelInvite)}`, {method: 'DELETE'});
            await loadUsers();
        }
    });
    $('#clusterForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const name = $('#clusterName').value.trim();
        if (!name || !activeProjectId) return;
        await api(`/api/networks/${encodeURIComponent(activeProjectId)}/groups`, {method: 'POST', body: JSON.stringify({name})});
        $('#clusterName').value = '';
        await reloadWorkspace();
        renderProjects();
    });
    $('#projectSettingsForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const name = $('#projectSettingsName').value.trim();
        const button = $('#saveProjectSettings');
        const error = $('#projectSettingsError');
        if (!name || !editingProjectId) return;
        button.disabled = true;
        error.hidden = true;
        try {
            await api(`/api/networks/${encodeURIComponent(editingProjectId)}`, {method: 'PATCH', body: JSON.stringify({name})});
            $('#projectSettingsDialog').close();
            await reloadWorkspace();
            renderProjects();
        } catch (cause) {
            error.textContent = cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
        }
    });
    $('#deleteProject')?.addEventListener('click', async () => {
        const project = projectFromId(editingProjectId);
        if (project?.role !== 'owner' || !window.confirm(`Xóa dự án “${project.name}”? Các trạm sẽ bị gỡ khỏi dự án và cần thiết lập lại.`)) return;
        const button = $('#deleteProject');
        const error = $('#projectSettingsError');
        button.disabled = true;
        error.hidden = true;
        try {
            await api(`/api/networks/${encodeURIComponent(editingProjectId)}`, {method: 'DELETE'});
            $('#projectSettingsDialog').close();
            activeProjectId = '';
            editingProjectId = '';
            state.networkId = '';
            state.groupId = '';
            if (location.pathname === '/management') history.replaceState({view: 'projects'}, '', '/management#projects');
            await reloadWorkspace();
            renderProjects();
        } catch (cause) {
            error.textContent = cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
        }
    });
    $('#clusterSettingsForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const name = $('#clusterSettingsName').value.trim();
        const button = $('#saveClusterSettings');
        const error = $('#clusterSettingsError');
        if (!name || !editingClusterId) return;
        button.disabled = true;
        error.hidden = true;
        try {
            await api(`/api/groups/${encodeURIComponent(editingClusterId)}`, {method: 'PATCH', body: JSON.stringify({name})});
            $('#clusterSettingsDialog').close();
            await reloadWorkspace();
            renderProjects();
        } catch (cause) {
            error.textContent = cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
        }
    });
    $('#deleteCluster')?.addEventListener('click', async () => {
        const group = state.groups.find((item) => item.id === editingClusterId);
        if (!group || !window.confirm(`Xóa cụm “${group.name}”? Các trạm trong cụm sẽ cần được thiết lập lại.`)) return;
        const button = $('#deleteCluster');
        const error = $('#clusterSettingsError');
        button.disabled = true;
        error.hidden = true;
        try {
            await api(`/api/groups/${encodeURIComponent(editingClusterId)}`, {method: 'DELETE'});
            $('#clusterSettingsDialog').close();
            editingClusterId = '';
            state.groupId = '';
            await reloadWorkspace();
            renderProjects();
        } catch (cause) {
            error.textContent = cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
        }
    });
    $('#userProjectSelect')?.addEventListener('change', loadUsers);
    const updatePasswordRequirements = bindInvitationMode();
    window.addEventListener('popstate', async () => {
        await setInitialView(loadAudit);
        activeProjectId = location.hash.startsWith('#projects/') ? decodeURIComponent(location.hash.slice('#projects/'.length)) : '';
        if (projectFromId(activeProjectId)) {
            state.networkId = activeProjectId;
            state.groupId = '';
            await loadGroups(activeProjectId);
        }
        renderProjects();
    });
    bindInvitationSubmit(updatePasswordRequirements);
    document.addEventListener('change', updateMemberPermission);
}
