import { api, waitForCommand } from './api.js';
import { bindDeviceActions, renderDevices, showDeviceError } from './devices.js';
import { openHealth, openInventory, openTags, refreshOpenHealth, saveTags } from './features.js';
import { openShellWindow } from './shell.js';
import { bindManagement, loadAudit, openManageDevice } from './management.js';
import { bindAdmin, loadUsers, navigateView, renderAdminWorkspace, setInitialView } from './admin.js';
import { $, state } from './state.js';
import { mountDashboard } from './view.js';
import { bindWorkspaceFilters, loadWorkspaceFilters } from './workspace.js';
import { bindMobileBase } from './mobile-base.js';

let refreshSequence = 0;
let provisionBusy = false;
const pendingProvisions = new Map();

function getProvision(deviceId) {
    if (pendingProvisions.has(deviceId)) return pendingProvisions.get(deviceId);
    try {
        const saved = JSON.parse(globalThis.sessionStorage?.getItem(`aitogy_provision:${deviceId}`) || 'null');
        if (saved?.requestId && saved?.name) pendingProvisions.set(deviceId, saved);
    } catch {}
    return pendingProvisions.get(deviceId);
}

function saveProvision(deviceId, operation) {
    pendingProvisions.set(deviceId, operation);
    try { globalThis.sessionStorage?.setItem(`aitogy_provision:${deviceId}`, JSON.stringify(operation)); } catch {}
}

function clearProvision(deviceId) {
    pendingProvisions.delete(deviceId);
    try { globalThis.sessionStorage?.removeItem(`aitogy_provision:${deviceId}`); } catch {}
}


async function waitForCommandCompletion(commandId, deviceId) {
    try {
        return await waitForCommand(commandId);
    } catch (error) {
        if (error.commandStatus === 'unavailable') {
            const operation = getProvision(deviceId);
            if (operation) saveProvision(deviceId, {...operation, commandId: null});
        } else if (error.terminal) clearProvision(deviceId);
        throw error;
    }
}

function renderAccount(user) {
    const username = user?.username || user?.email || 'Tài khoản';
    $('#accountEmail').textContent = username;
    $('#avatarInitial').textContent = username.slice(0, 1).toUpperCase();
}

function openProvision(deviceId) {
    if (provisionBusy) return;
    state.provisioningDeviceId = deviceId;
    const pending = getProvision(deviceId);
    const device = state.devices.find((item) => item.id === deviceId);
    const error = $('#provisionError');
    $('#provisionName').disabled = pendingProvisions.has(deviceId);
    $('#submitProvision').textContent = pendingProvisions.has(deviceId) ? 'Kiểm tra lại' : 'Kích hoạt agent';
    $('#provisionStatus').hidden = !pending;
    if (pending) $('#provisionStatus').textContent = 'Yêu cầu trước chưa có kết quả. Chọn Kiểm tra lại để tiếp tục.';
    $('#provisionName').value = pendingProvisions.get(deviceId)?.name || (device?.name && device.name !== device.id ? device.name : '');
    error.classList.remove('is-warning');
    error.hidden = true;
    if (device && !device.mqtt_connected && !device.websocket_connected) {
        error.textContent = 'Agent chưa kết nối kênh điều khiển. Bạn vẫn có thể thử lại; hệ thống sẽ báo rõ nếu chưa gửi được lệnh.';
        error.classList.add('is-warning');
        error.hidden = false;
    }
    $('#provisionDialog').showModal();
    (pendingProvisions.has(deviceId) ? $('#submitProvision') : $('#provisionName')).focus();
}

function closeProvision(event) {
    if (provisionBusy) { event?.preventDefault(); return; }
    const dialog = $('#provisionDialog');
    if (dialog?.open) dialog.close();
    state.provisioningDeviceId = null;
}

async function submitProvision(event) {
    event.preventDefault();
    const name = $('#provisionName').value.trim();
    const error = $('#provisionError');
    const button = $('#submitProvision');
    if (provisionBusy || !state.provisioningDeviceId) return;
    if (!name) {
        error.textContent = 'Vui lòng nhập tên thiết bị.';
        error.hidden = false;
        $('#provisionName').focus();
        return;
    }
    const deviceId = state.provisioningDeviceId;
    const form = $('#provisionForm');
    const progress = $('#provisionStatus');
    let completed = false;
    provisionBusy = true;
    const controls = [...form.querySelectorAll('input, button')];
    controls.forEach((control) => { control.disabled = true; });
    form.setAttribute('aria-busy', 'true');
    button.setAttribute('aria-busy', 'true');
    button.textContent = 'Đang kiểm tra…';
    progress.textContent = 'Đang kiểm tra trạng thái agent.';
    progress.hidden = false;
    error.classList.remove('is-warning');
    error.hidden = true;
    try {
        // Read the device directly: an active list filter may hide it after activation.
        let {device} = await api(`/api/devices/${encodeURIComponent(deviceId)}`);
        if (!device?.provisioned) {
            let operation = getProvision(deviceId);
            if (!operation) {
                operation = {name, requestId: globalThis.crypto.randomUUID()};
                saveProvision(deviceId, operation); // Persist before POST, including a lost response.
            }
            let commandId = operation.commandId;
            if (!commandId) {
                button.textContent = 'Đang gửi lệnh…';
                progress.textContent = 'Đang gửi yêu cầu thiết lập tới agent.';
                const command = await api(`/api/devices/${encodeURIComponent(deviceId)}/provision`, {
                    method: 'POST',
                    body: JSON.stringify({name: operation.name, request_id: operation.requestId}),
                });
                if (!command.command_id) throw new Error('Máy chủ không trả về mã lệnh. Vui lòng làm mới trạng thái agent.');
                commandId = command.command_id;
                saveProvision(deviceId, {...operation, commandId});
            }
            button.textContent = 'Đang chờ agent…';
            progress.textContent = 'Đã gửi yêu cầu. Đang chờ agent xác nhận, tối đa 65 giây.';
            await waitForCommandCompletion(commandId, deviceId);
            progress.textContent = 'Agent đã xác nhận. Đang đồng bộ trạng thái.';
            ({device} = await api(`/api/devices/${encodeURIComponent(deviceId)}`));
            if (!device?.provisioned) throw new Error('Agent đã xác nhận nhưng trạng thái chưa đồng bộ. Chọn Kiểm tra lại để cập nhật.');
        }
        clearProvision(deviceId);
        progress.textContent = 'Thiết lập thành công.';
        completed = true;
    } catch (cause) {
        if ([409, 422].includes(cause.status)) clearProvision(deviceId);
        progress.hidden = true;
        error.textContent = cause.message || 'Không hoàn tất thiết lập. Vui lòng thử lại.';
        error.hidden = false;
        error.focus();
    } finally {
        provisionBusy = false;
        controls.forEach((control) => { control.disabled = false; });
        $('#provisionName').disabled = pendingProvisions.has(deviceId);
        form.removeAttribute('aria-busy');
        button.removeAttribute('aria-busy');
        button.textContent = pendingProvisions.has(deviceId) ? 'Kiểm tra lại' : 'Kích hoạt agent';
    }
    if (completed) {
        closeProvision();
        await refresh();
    }
}

function renderControlIndicators(mqtt) {
    const dot = $('#controlDot');
    if (dot) dot.className = `status-dot${mqtt ? ' online' : ''}`;
    const icon = $('#controlIcon');
    if (icon) icon.className = `control-icon bi ${mqtt ? 'bi-check-circle-fill is-ok' : 'bi-exclamation-triangle-fill is-danger'}`;
}

function renderControlSummary(mqtt, available) {
    const mqttStatus = mqtt ? 'MQTT đã kết nối' : 'MQTT mất kết nối';
    const status = $('#controlStatus');
    if (status) status.textContent = available ? mqttStatus : 'Không kiểm tra được MQTT';
    const metricControl = $('#metricControl');
    if (metricControl) {
        const controlStatus = mqtt ? 'Sẵn sàng' : 'Mất kết nối';
        metricControl.textContent = available ? controlStatus : 'Không rõ';
        metricControl.closest('.metric-card')?.classList.toggle('is-warning', !mqtt);
    }
    const detail = $('#controlDetail');
    const mqttDetail = mqtt ? 'Health OK · MQTT đã kết nối.' : 'Health OK · MQTT mất kết nối; WebSocket là đường dự phòng.';
    if (detail) detail.textContent = available ? mqttDetail : 'Health HTTP không phản hồi; chưa xác định được trạng thái MQTT.';
}

function renderControlOperation(mqtt, available) {
    const operation = $('#managementOperation');
    const operationStatus = mqtt ? 'Hệ thống điều khiển sẵn sàng' : 'MQTT mất kết nối';
    if (operation) operation.textContent = available ? operationStatus : 'Không kiểm tra được health';
    const operationDetail = $('#managementOperationDetail');
    const mqttOperationDetail = mqtt ? 'MQTT đã kết nối, agent có thể nhận lệnh.' : 'WebSocket dự phòng vẫn hoạt động nếu agent đã kết nối.';
    if (operationDetail) operationDetail.textContent = available ? mqttOperationDetail : 'Health HTTP không phản hồi.';
}

function renderControlHealth(health, available = true) {
    const mqtt = available && Boolean(health?.mqtt);
    renderControlIndicators(mqtt);
    renderControlSummary(mqtt, available);
    renderControlOperation(mqtt, available);
}

function deviceFilterQuery() {
    const params = new URLSearchParams();
    if (state.query) params.set('q', state.query);
    if (state.statusFilter) params.set('status_filter', state.statusFilter);
    if (state.networkId) params.set('network_id', state.networkId);
    if (state.groupId) params.set('group_id', state.groupId);
    return params.toString() ? `?${params}` : '';
}

async function renderDeviceRefresh(result) {
    if (result.status === 'rejected') {
        const error = result.reason instanceof Error ? result.reason : new Error('Không tải được danh sách thiết bị.');
        if ($('#lastUpdated')) $('#lastUpdated').textContent = 'Chưa đồng bộ được';
        showDeviceError(error);
        return;
    }
    state.devices = result.value?.devices || [];
    state.page = Math.min(state.page, Math.max(1, Math.ceil(state.devices.length / state.pageSize)));
    const syncTime = `Đồng bộ lúc ${new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}`;
    if ($('#lastUpdated')) $('#lastUpdated').textContent = syncTime;
    if ($('#overviewLastUpdated')) $('#overviewLastUpdated').textContent = syncTime;
    renderDevices();
    await refreshOpenHealth();
}

async function refresh() {
    const sequence = ++refreshSequence;
    const deviceView = Boolean($('#deviceList'));
    const refreshButton = $('#refreshButton');
    refreshButton?.setAttribute('aria-busy', 'true');
    const query = deviceFilterQuery();
    const [devicesResult, healthResult] = await Promise.allSettled([
        deviceView ? api(`/api/devices${query}`) : Promise.resolve(null),
        api('/health/ready'),
    ]);
    try {
        if (sequence !== refreshSequence) return;
        if (healthResult.status === 'fulfilled') renderControlHealth(healthResult.value, true);
        else renderControlHealth(null, false);
        if (deviceView) await renderDeviceRefresh(devicesResult);
    } finally {
        if (sequence === refreshSequence) refreshButton?.removeAttribute('aria-busy');
    }
}


function initThemeToggle() {
    const applyTheme = (theme, persist = true) => {
        const validTheme = theme === 'dark' ? 'dark' : 'light';
        document.documentElement.dataset.theme = validTheme;
        if (persist) {
            try { localStorage.setItem('theme', validTheme); } catch (_) {}
        }
        const themeColor = validTheme === 'dark' ? '#071114' : '#f4f8f7';
        document.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeColor);
        document.querySelectorAll('#theme-toggle').forEach((btn) => {
            btn.setAttribute('aria-label', validTheme === 'dark' ? 'Chuyển giao diện sáng' : 'Chuyển giao diện tối');
            btn.setAttribute('aria-pressed', String(validTheme === 'dark'));
        });
        window.dispatchEvent(new CustomEvent('themeChanged', { detail: { theme: validTheme } }));
    };

    const stored = localStorage.getItem('theme');
    const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
    applyTheme(stored || (systemDark ? 'dark' : 'light'), false);

    document.addEventListener('click', (e) => {
        const toggle = e.target.closest('#theme-toggle');
        if (toggle) {
            const current = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
            applyTheme(current === 'dark' ? 'light' : 'dark', true);
        }
    });

    if (window.matchMedia) {
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem('theme')) applyTheme(e.matches ? 'dark' : 'light', false);
        });
    }

    window.addEventListener('storage', (e) => {
        if (e.key === 'theme' && (e.newValue === 'dark' || e.newValue === 'light')) {
            applyTheme(e.newValue, false);
        }
    });
}

async function bootDashboard() {
    const {user} = await api('/api/auth/me');
    await mountDashboard();
    document.getElementById('auth-loading').remove();
    renderAccount(user);
    localStorage.setItem('aitogy_user', JSON.stringify(user));
    initThemeToggle();
    bindMobileBase();
    $('#overviewRefreshButton')?.addEventListener('click', refresh);
    $('#overviewPairingBtn')?.addEventListener('click', () => $('#pairingDialog')?.showModal());
    $('#overviewAddAgentBtn')?.addEventListener('click', () => $('#pairingDialog')?.showModal());
    document.addEventListener('click', async (event) => {
        const navLink = event.target.closest('[data-nav-href]');
        if (!navLink) return;
        const href = navLink.dataset.navHref || navLink.getAttribute('href');
        if (!href) return;
        if (location.pathname === '/mobile-base') return;

        // If currently on /management, full navigation is required to go to /dashboard or /devices
        if (location.pathname === '/management') {
            if (href === '/dashboard' || href === '/devices' || href === '/') {
                window.location.assign(href);
                return;
            }
        }

        // If heading to /management from /dashboard or /devices, full navigation is required
        if (href === '/management') {
            window.location.assign('/management');
            return;
        }

        // Client-side view switch between /dashboard (overview) and /devices
        if (href === '/dashboard' || href === '/' || href === '/devices') {
            event.preventDefault();
            const targetView = (href === '/dashboard' || href === '/') ? 'overview' : 'devices';
            await navigateView(targetView, loadAudit);
        }
    });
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
        if (dialog?.id === 'provisionDialog') closeProvision();
        else if (dialog?.open) dialog.close();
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
        refresh().catch(showDeviceError);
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
        if (state.managementView === 'users') await loadUsers();
    });
    await Promise.allSettled([loadWorkspaceFilters()]);
    renderAdminWorkspace();
    if (location.pathname !== '/mobile-base') await setInitialView(loadAudit);
    await refresh();
    window.setInterval(() => {
        if (document.visibilityState === 'visible') refresh().catch(showDeviceError);
    }, 15000);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') refresh().catch(showDeviceError);
    });
}

function handleBootError(error) {
    if (error.status === 401) return;
    const status = document.getElementById('auth-loading');
    if (status) {
        status.textContent = `${error.message} Vui lòng tải lại trang.`;
        status.setAttribute('role', 'alert');
    }
    console.error('Aitogy dashboard khởi động thất bại', error);
}

try { await bootDashboard(); } catch (error) { handleBootError(error); }
