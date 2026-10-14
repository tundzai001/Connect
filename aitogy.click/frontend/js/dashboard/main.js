import { api } from './api.js';
import { bindDeviceActions, renderDevices, showDeviceError } from './devices.js';
import { openHealth, openInventory, openTags, refreshOpenHealth, saveTags } from './features.js';
import { openShellWindow } from './shell.js';
import { bindManagement, loadAudit, openManageDevice } from './management.js';
import { bindAdmin, renderAdminWorkspace, setInitialView } from './admin.js';
import { $, state } from './state.js';
import { mountDashboard } from './view.js';
import { bindWorkspaceFilters, loadWorkspaceFilters } from './workspace.js';

const PROVISION_POLL_INTERVAL_MS = 800;
const PROVISION_TIMEOUT_MS = 30000;

const wait = (milliseconds) => new Promise((resolve) => window.setTimeout(resolve, milliseconds));

async function waitForCommandCompletion(commandId) {
    const deadline = Date.now() + PROVISION_TIMEOUT_MS;
    while (Date.now() < deadline) {
        await wait(PROVISION_POLL_INTERVAL_MS);
        const remaining = deadline - Date.now();
        if (remaining <= 0) break;
        const command = await api(`/api/commands/${encodeURIComponent(commandId)}`, {timeoutMs: Math.min(15000, remaining)});
        if (command.status === 'completed') return command;
        if (command.status === 'failed') throw new Error('Agent từ chối lệnh thiết lập. Vui lòng kiểm tra log agent.');
        if (command.status === 'unavailable') throw new Error('Kênh điều khiển agent không khả dụng. Vui lòng kiểm tra kết nối MQTT.');
    }
    throw new Error('Đã gửi lệnh nhưng agent chưa xác nhận. Vui lòng kiểm tra kết nối MQTT và log agent.');
}

function renderAccount(user) {
    const username = user?.username || user?.email || 'Tài khoản';
    $('#accountEmail').textContent = username;
    $('#avatarInitial').textContent = username.slice(0, 1).toUpperCase();
}

async function loadAccount() {
    try {
        const cached = JSON.parse(localStorage.getItem('aitogy_user') || 'null');
        if (cached) renderAccount(cached);
    } catch {
        localStorage.removeItem('aitogy_user');
    }
    const response = await api('/api/auth/me');
    renderAccount(response.user);
    localStorage.setItem('aitogy_user', JSON.stringify(response.user));
}

function openProvision(deviceId) {
    state.provisioningDeviceId = deviceId;
    const device = state.devices.find((item) => item.id === deviceId);
    const error = $('#provisionError');
    $('#provisionName').value = device?.name && device.name !== device.id ? device.name : '';
    error.classList.remove('is-warning');
    error.hidden = true;
    if (device && !device.mqtt_connected && !device.websocket_connected) {
        error.textContent = 'Agent chưa kết nối kênh điều khiển. Bạn vẫn có thể thử lại; hệ thống sẽ báo rõ nếu chưa gửi được lệnh.';
        error.classList.add('is-warning');
        error.hidden = false;
    }
    $('#provisionDialog').showModal();
    $('#provisionName').focus();
}

function closeProvision() {
    const dialog = $('#provisionDialog');
    if (dialog?.open) dialog.close();
    state.provisioningDeviceId = null;
}

async function submitProvision(event) {
    event.preventDefault();
    const name = $('#provisionName').value.trim();
    const error = $('#provisionError');
    const button = $('#submitProvision');
    if (!name || !state.provisioningDeviceId) return;
    const deviceId = state.provisioningDeviceId;
    const idleLabel = button.textContent;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    button.textContent = 'Đang gửi lệnh…';
    error.classList.remove('is-warning');
    error.hidden = true;
    try {
        const command = await api(`/api/devices/${encodeURIComponent(deviceId)}/provision`, {
            method: 'POST',
            body: JSON.stringify({name}),
        });
        button.textContent = 'Đang chờ agent…';
        await waitForCommandCompletion(command.command_id);
        await refresh();
        const device = state.devices.find((item) => item.id === deviceId);
        if (!device?.provisioned) throw new Error('Agent đã xác nhận nhưng trạng thái thiết lập chưa đồng bộ. Vui lòng làm mới và thử lại.');
        closeProvision();
    } catch (cause) {
        error.textContent = cause.message;
        error.hidden = false;
    } finally {
        button.disabled = false;
        button.removeAttribute('aria-busy');
        button.textContent = idleLabel;
    }
}

function renderControlHealth(health, available = true) {
    const mqtt = available && Boolean(health?.mqtt);
    const dot = $('#controlDot');
    if (dot) dot.className = `status-dot${mqtt ? ' online' : ''}`;
    const icon = $('#controlIcon');
    if (icon) icon.className = `control-icon bi ${mqtt ? 'bi-check-circle-fill is-ok' : 'bi-exclamation-triangle-fill is-danger'}`;
    const status = $('#controlStatus');
    if (status) status.textContent = !available ? 'Không kiểm tra được MQTT' : mqtt ? 'MQTT đã kết nối' : 'MQTT mất kết nối';
    const metricControl = $('#metricControl');
    if (metricControl) {
        metricControl.textContent = !available ? 'Không rõ' : mqtt ? 'Sẵn sàng' : 'Mất kết nối';
        metricControl.closest('.metric-card')?.classList.toggle('is-warning', !mqtt);
    }
    const detail = $('#controlDetail');
    if (detail) detail.textContent = !available
        ? 'Health HTTP không phản hồi; chưa xác định được trạng thái MQTT.'
        : mqtt
            ? 'Health OK · MQTT đã kết nối.'
            : 'Health OK · MQTT mất kết nối; WebSocket là đường dự phòng.';
    const operation = $('#managementOperation');
    if (operation) operation.textContent = !available
        ? 'Không kiểm tra được health'
        : mqtt ? 'Hệ thống điều khiển sẵn sàng' : 'MQTT mất kết nối';
    const operationDetail = $('#managementOperationDetail');
    if (operationDetail) operationDetail.textContent = !available
        ? 'Health HTTP không phản hồi.'
        : mqtt ? 'MQTT đã kết nối, agent có thể nhận lệnh.' : 'WebSocket dự phòng vẫn hoạt động nếu agent đã kết nối.';
}

async function refresh() {
    const deviceView = Boolean($('#deviceList'));
    const refreshButton = $('#refreshButton');
    refreshButton?.setAttribute('aria-busy', 'true');
    const params = new URLSearchParams();
    if (state.query) params.set('q', state.query);
    if (state.statusFilter) params.set('status_filter', state.statusFilter);
    if (state.networkId) params.set('network_id', state.networkId);
    if (state.groupId) params.set('group_id', state.groupId);
    const query = params.toString() ? `?${params}` : '';
    const [devicesResult, healthResult] = await Promise.allSettled([
        deviceView ? api(`/api/devices${query}`) : Promise.resolve(null),
        api('/health/ready'),
    ]);
    try {
        if (healthResult.status === 'fulfilled') renderControlHealth(healthResult.value, true);
        else renderControlHealth(null, false);
        if (!deviceView) return;
        if (devicesResult.status === 'rejected') {
            const error = devicesResult.reason instanceof Error ? devicesResult.reason : new Error('Không tải được danh sách thiết bị.');
            if ($('#lastUpdated')) $('#lastUpdated').textContent = 'Chưa đồng bộ được';
            showDeviceError(error);
            return;
        }
        state.devices = devicesResult.value?.devices || [];
        state.page = Math.min(state.page, Math.max(1, Math.ceil(state.devices.length / state.pageSize)));
        $('#lastUpdated').textContent = `Đồng bộ lúc ${new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}`;
        renderDevices();
        await refreshOpenHealth();
    } finally {
        refreshButton?.removeAttribute('aria-busy');
    }
}

async function bootDashboard() {
    await mountDashboard();
    bindDeviceActions((deviceId) => openShellWindow(deviceId, state.devices), openProvision, openInventory, openHealth, openTags, (deviceId) => openManageDevice(deviceId).catch((error) => window.alert(error.message)));
    bindManagement(refresh);
    $('#refreshButton')?.addEventListener('click', refresh);
    $('#cancelProvision')?.addEventListener('click', closeProvision);
    $('#provisionDialog')?.addEventListener('cancel', closeProvision);
    $('#provisionForm')?.addEventListener('submit', submitProvision);
    $('#tagsForm')?.addEventListener('submit', (event) => saveTags(event, refresh));
    document.addEventListener('click', (event) => {
        const button = event.target.closest('[data-close-dialog]');
        const dialog = button && document.getElementById(button.dataset.closeDialog);
        if (dialog?.open) dialog.close();
    });
    $('#deviceSearch')?.addEventListener('input', (event) => {
        state.query = event.target.value.trim();
        state.page = 1;
        window.clearTimeout(state.searchTimer);
        state.searchTimer = window.setTimeout(refresh, 250);
    });
    $('#statusFilter')?.addEventListener('change', (event) => {
        state.statusFilter = event.target.value;
        state.page = 1;
        refresh();
    });
    $('#exportAudit')?.addEventListener('click', async () => {
        const button = $('#exportAudit');
        button.disabled = true;
        try {
            const token = localStorage.getItem('aitogy_access_token');
            const response = await fetch('/api/audit-events/export.csv', {headers: token ? {Authorization: `Bearer ${token}`} : {}});
            if (!response.ok) throw new Error(`Xuất nhật ký thất bại (${response.status})`);
            const blob = await response.blob();
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'aitogy-audit.csv';
            link.click();
            URL.revokeObjectURL(link.href);
    } catch (error) {
            window.alert(`Không thể xuất nhật ký: ${error.message}`);
        } finally {
            button.disabled = false;
        }
    });
    $('#logoutButton')?.addEventListener('click', (event) => {
        if (!window.confirm('Bạn có chắc muốn đăng xuất khỏi Aitogy Connect?')) return;
        const button = event.currentTarget;
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        localStorage.removeItem('aitogy_access_token');
        localStorage.removeItem('aitogy_user');
        window.location.assign('/login');
    });
    const reloadWorkspace = async () => {
        await loadWorkspaceFilters();
        renderAdminWorkspace();
    };
    bindWorkspaceFilters(async () => {
        renderAdminWorkspace();
        await refresh();
    });
    bindAdmin(refresh, reloadWorkspace, loadAudit);
    $('#managementRefresh')?.addEventListener('click', async () => {
        await reloadWorkspace();
        if (state.managementView === 'users') await import('./admin.js').then(({loadUsers}) => loadUsers());
    });
    await Promise.allSettled([loadAccount(), loadWorkspaceFilters()]);
    renderAdminWorkspace();
    await setInitialView(loadAudit);
    await refresh();
    window.setInterval(refresh, 15000);
}

bootDashboard().catch((error) => console.error('Aitogy dashboard khởi động thất bại', error));
