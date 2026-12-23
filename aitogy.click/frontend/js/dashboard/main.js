import { backend, waitForCommand } from '../api.js';
import { clearToken, getToken } from '../auth.js';
import { bindDeviceActions, renderDevices, showDeviceError } from './devices.js';
import { openHealth, openInventory, openTags, refreshOpenHealth, saveTags } from './features.js';
import { openShellWindow } from './shell.js';
import { bindManagement, loadAudit, openManageDevice, openPairing } from './management.js';
import { bindAdmin, loadUsers, navigateView, renderAdminWorkspace, setInitialView } from './admin.js';
import { $, state } from './state.js';
import { mountDashboard } from './view.js';
import { bindWorkspaceFilters, loadWorkspaceFilters } from './workspace.js';
import { bindMobileBase } from './mobile-base.js';

let refreshSequence = 0;
let provisionBusy = false;
let roverPermissionSequence = 0;
let monitoringOtaDevice;
let resetTarget = {kind: '', deviceId: ''};
let baseRestartDeviceId = '';
let baseRestartTimer = 0;
const pendingProvisions = new Map();
const pendingDeletes = new Set();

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

function openRoverCreate() {
    const select = $('#roverCreateDevice');
    const projectId = state.monitorProject;
    if (!select || !projectId || projectId === 'unassigned' || !canManageRover({network_id: projectId}) || provisionBusy) return false;
    state.roverCreateProject = projectId;
    const projectName = state.networks.find(project => project.id === projectId)?.name
        || state.devices.find(device => device.network_id === projectId)?.network_name;
    $('#roverCreateProject').textContent = projectName ? `Dự án · ${projectName}` : '';
    $('#roverCreateForm')?.reset?.();
    select.replaceChildren(new Option('Chọn chip Rover chưa thiết lập', ''));
    const candidates = state.devices.filter(device => roverCreateCandidate(device, projectId));
    for (const device of candidates) select.add(new Option(`${device.name || 'Rover'} · ${device.id}`, device.id));
    $('#roverCreateError').hidden = true;
    $('#roverCreateStatus').hidden = candidates.length > 0;
    $('#roverCreateStatus').textContent = candidates.length ? '' : 'Chưa thấy chip Rover mới đang kết nối. Kết nối Rover rồi làm mới danh sách.';
    $('#submitRoverCreate').disabled = candidates.length === 0;
    $('#roverCreateDialog').showModal();
    if (candidates.length) select.focus();
    return true;
}

function canManageRover(device) {
    if (['owner', 'admin'].includes(state.user?.role)) return true;
    const networkId = device?.network_id || device?.group?.network_id;
    return ['owner', 'admin'].includes(state.networks.find((network) => network.id === networkId)?.role);
}

function roverCreateCandidate(device, projectId) {
    if (device?.device_type !== 'rover_monitoring' || device.provisioned ||
        !(device.mqtt_connected || device.websocket_connected)) return false;
    const networkId = device.network_id || device.group?.network_id;
    return networkId === projectId || (!networkId && canManageRover(device));
}

async function syncRoverCreateFields() {
    const sequence = ++roverPermissionSequence;
    const deviceId = $('#roverCreateDevice').value;
    let device = state.devices.find((item) => item.id === deviceId);
    $('#roverCreateId').value = device?.id || '';
    let allowed = canManageRover(device);
    if (deviceId && !allowed && !device?.network_id && !device?.group?.network_id) {
        $('#roverCreateConfig').querySelectorAll('input, select').forEach((control) => { control.disabled = true; });
        $('#submitRoverCreate').disabled = true;
        try { device = (await backend.device(deviceId)).device || device; } catch {}
        if (sequence !== roverPermissionSequence || $('#roverCreateDevice').value !== deviceId) return;
        allowed = canManageRover(device);
    }
    $('#roverCreateConfig').querySelectorAll('input, select').forEach((control) => { control.disabled = Boolean(device) && !allowed; });
    $('#submitRoverCreate').disabled = !device || !allowed;
    $('#roverCreatePermission').hidden = !device || allowed;
}

async function submitRoverCreate(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const button = $('#submitRoverCreate');
    const error = $('#roverCreateError');
    const status = $('#roverCreateStatus');
    const deviceId = $('#roverCreateDevice').value;
    const name = $('#roverCreateName').value.trim();
    const projectId = state.roverCreateProject;
    const device = state.devices.find(item => item.id === deviceId);
    if (!deviceId || !name || provisionBusy || !projectId || !canManageRover({network_id: projectId}) ||
        !roverCreateCandidate(device, projectId)) return;
    const controls = [...form.querySelectorAll('input, select, button')];
    const previousDisabled = controls.map((control) => control.disabled);
    provisionBusy = true;
    controls.forEach((control) => { control.disabled = true; });
    form.setAttribute('aria-busy', 'true');
    error.hidden = true;
    status.hidden = false;
    try {
        if (!device.network_id && !device.group?.network_id) {
            status.textContent = 'Đang gán Rover vào dự án…';
            await backend.placeDevice(deviceId, null, projectId);
            device.network_id = projectId;
        }
        status.textContent = 'Đang thiết lập danh tính và tên Rover…';
        const requestId = crypto.randomUUID();
        const provision = await backend.provisionDevice(deviceId, {
            name,
            request_id: requestId,
            websocket_base_url: $('#roverCreateWebsocket').value.trim(),
        });
        await waitForCommand(provision.command_id);
        status.textContent = 'Đã thiết lập chip. Đang lưu cấu hình NTRIP…';
        const config = await backend.saveRoverNtrip(deviceId, {
            name,
            websocket_base_url: $('#roverCreateWebsocket').value.trim(),
            host: $('#roverCreateHost').value.trim(),
            port: Number($('#roverCreatePort').value),
            username: $('#roverCreateUsername').value.trim(),
            password: $('#roverCreatePassword').value,
            mountpoint: $('#roverCreateMountpoint').value.trim(),
            ...($('#roverCreateVersion') ? {
                ntrip_version: $('#roverCreateVersion').value,
                data_host: $('#roverCreateDataHost').value.trim(),
                data_tls: $('#roverCreateDataTls').value === 'tls',
                data_port: Number($('#roverCreateDataPort').value || 1883),
                data_username: $('#roverCreateDataUsername').value.trim(),
                data_password: $('#roverCreateDataPassword').value,
                data_topic: $('#roverCreateDataTopic').value.trim(),
            } : {}),
        });
        await waitForCommand(config.command_id);
        status.textContent = 'Tạo Rover và lưu cấu hình thành công.';
        await refresh();
        window.setTimeout(() => $('#roverCreateDialog')?.close(), 500);
    } catch (cause) {
        error.textContent = cause.message || 'Không tạo được Rover.';
        error.hidden = false;
    } finally {
        provisionBusy = false;
        controls.forEach((control, index) => { control.disabled = previousDisabled[index]; });
        form.removeAttribute('aria-busy');
    }
}

function setBaseRestartProgress(pct) {
    const rounded = Math.round(Math.max(0, Math.min(100, pct)));
    const bar = $('#baseRestartProgressBar');
    const label = $('#baseRestartProgressPct');
    if (bar) bar.style.width = `${rounded}%`;
    if (label) label.textContent = `${rounded}%`;
}

async function runBaseRestartRequest(deviceId, sudoPassword = '') {
    const status = $('#baseRestartStatus');
    const check = $('#baseRestartCheck');
    const pwdWrap = $('#baseRestartPasswordWrap');
    const progWrap = $('#baseRestartProgressWrap');
    const submitBtn = $('#confirmBaseRestart');
    const form = $('#baseRestartForm');
    window.clearInterval(baseRestartTimer);
    if (check) check.hidden = true;
    if (status) {
        status.hidden = false;
        status.className = 'provision-status';
        status.textContent = sudoPassword ? 'Đang xác thực mật khẩu sudo…' : 'Đang gửi lệnh khởi động lại geodetic-agent.service…';
    }
    if (submitBtn) submitBtn.disabled = true;
    form?.setAttribute('aria-busy', 'true');
    if (!sudoPassword && progWrap) {
        progWrap.hidden = false;
        setBaseRestartProgress(20);
    }
    try {
        const command = await backend.restartBaseService(deviceId, sudoPassword);
        await waitForCommand(command.command_id);
        if (pwdWrap) pwdWrap.hidden = true;
        if (submitBtn) submitBtn.hidden = true;
        if (check) check.hidden = false;
        if (status) status.hidden = true;
        if (progWrap) progWrap.hidden = false;
        let pct = 25;
        setBaseRestartProgress(pct);
        await new Promise((resolve) => window.setTimeout(resolve, 450));
        await new Promise((resolve) => {
            baseRestartTimer = window.setInterval(() => {
                pct = Math.min(100, pct + 25);
                setBaseRestartProgress(pct);
                if (pct >= 100) {
                    window.clearInterval(baseRestartTimer);
                    baseRestartTimer = 0;
                    resolve();
                }
            }, 180);
        });
        if (status) {
            status.hidden = false;
            status.textContent = 'Đã khởi động lại geodetic-agent.service thành công.';
        }
        await refresh();
        window.setTimeout(() => $('#baseRestartDialog')?.close(), 800);
    } catch (error) {
        window.clearInterval(baseRestartTimer);
        if (progWrap) progWrap.hidden = true;
        const resultErr = error?.commandResult?.error;
        if (error?.commandResult?.needs_password || resultErr === 'sudo_password_required' || resultErr === 'invalid_sudo_password') {
            if (pwdWrap) pwdWrap.hidden = false;
            if (submitBtn) {
                submitBtn.hidden = false;
                submitBtn.disabled = false;
            }
            const input = $('#baseRestartPassword');
            if (input) {
                input.value = '';
                input.focus();
            }
            if (status) {
                status.hidden = false;
                status.className = resultErr === 'invalid_sudo_password' ? 'provision-error' : 'provision-status';
                status.textContent = resultErr === 'invalid_sudo_password'
                    ? 'Mật khẩu sudo không đúng, vui lòng nhập lại.'
                    : 'Pi yêu cầu mật khẩu sudo để khởi động lại service.';
            }
            return;
        }
        if (status) {
            status.hidden = false;
            status.className = 'provision-error';
            status.textContent = error?.commandResult?.error || error?.message || 'Không khởi động lại được service.';
        }
        if (submitBtn && pwdWrap && !pwdWrap.hidden) submitBtn.disabled = false;
    } finally {
        form?.removeAttribute('aria-busy');
    }
}

function openBaseRestart(deviceId) {
    baseRestartDeviceId = deviceId;
    const pwdInput = $('#baseRestartPassword');
    if (pwdInput) pwdInput.value = '';
    if ($('#baseRestartPasswordWrap')) $('#baseRestartPasswordWrap').hidden = true;
    if ($('#confirmBaseRestart')) $('#confirmBaseRestart').hidden = true;
    if ($('#baseRestartCheck')) $('#baseRestartCheck').hidden = true;
    if ($('#baseRestartProgressWrap')) $('#baseRestartProgressWrap').hidden = true;
    $('#baseRestartDialog')?.showModal();
    void runBaseRestartRequest(deviceId);
}

async function submitBaseRestart(event) {
    event.preventDefault();
    const pwd = $('#baseRestartPassword')?.value || '';
    if (!baseRestartDeviceId || !pwd) {
        $('#baseRestartPassword')?.focus();
        return;
    }
    await runBaseRestartRequest(baseRestartDeviceId, pwd);
}

const RESET_DIALOGS = {
    rover: {
        dialog: '#roverResetDialog', id: '#roverResetId', confirm: '#roverResetConfirm',
        status: '#roverResetStatus', button: '#confirmRoverReset',
        pendingText: 'Đang yêu cầu Rover xóa NVS và khởi động lại…',
        doneText: 'Đã xác nhận reset. Rover sẽ khởi động lại ở trạng thái chưa thiết lập.',
        failText: 'Không reset được Rover.',
        start: (id) => backend.resetRover(id),
        finalize: (id, cmdId) => backend.finalizeRoverReset(id, cmdId),
    },
    agent: {
        dialog: '#agentResetDialog', id: '#agentResetId', confirm: '#agentResetConfirm',
        status: '#agentResetStatus', button: '#confirmAgentReset',
        pendingText: 'Đang gửi lệnh reset mới tới agent…',
        doneText: 'Đã reset thành công. Agent sẽ khởi động lại với serial mới.',
        failText: 'Không reset được agent.',
        start: (id) => backend.resetDevice(id),
        finalize: (id, cmdId) => backend.finalizeDeviceReset(id, cmdId),
    },
};

function openResetDialog(kind, deviceId) {
    const cfg = RESET_DIALOGS[kind];
    resetTarget = {kind, deviceId};
    $(cfg.id).textContent = deviceId;
    $(cfg.confirm).value = '';
    $(cfg.status).hidden = true;
    $(cfg.button).disabled = false;
    $(cfg.dialog).showModal();
    $(cfg.confirm).focus();
}

async function submitResetDialog(kind, event) {
    event.preventDefault();
    const cfg = RESET_DIALOGS[kind];
    const deviceId = resetTarget.kind === kind ? resetTarget.deviceId : '';
    if (!deviceId || $(cfg.confirm).value !== deviceId) {
        $(cfg.status).textContent = 'ID xác nhận không khớp.';
        $(cfg.status).hidden = false;
        return;
    }
    const form = event.currentTarget;
    const button = $(cfg.button);
    const status = $(cfg.status);
    button.disabled = true;
    form.setAttribute('aria-busy', 'true');
    status.hidden = false;
    status.textContent = cfg.pendingText;
    try {
        const command = await cfg.start(deviceId);
        await waitForCommand(command.command_id);
        await cfg.finalize(deviceId, command.command_id);
        status.textContent = cfg.doneText;
        await refresh();
        window.setTimeout(() => $(cfg.dialog)?.close(), 700);
    } catch (error) {
        status.textContent = error.message || cfg.failText;
        button.disabled = false;
    } finally {
        form.removeAttribute('aria-busy');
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

async function provisionDevice(deviceId, name, button, progress) {
    // Read the device directly: an active list filter may hide it after activation.
    let {device} = await backend.device(deviceId);
    if (device?.provisioned) return;
    let operation = getProvision(deviceId);
    if (!operation) {
        operation = {name, requestId: globalThis.crypto.randomUUID()};
        saveProvision(deviceId, operation); // Persist before POST, including a lost response.
    }
    let commandId = operation.commandId;
    if (!commandId) {
        button.textContent = 'Đang gửi lệnh…';
        progress.textContent = 'Đang gửi yêu cầu thiết lập tới agent.';
        const command = await backend.provisionDevice(deviceId, {name: operation.name, request_id: operation.requestId});
        if (!command.command_id) throw new Error('Máy chủ không trả về mã lệnh. Vui lòng làm mới trạng thái agent.');
        commandId = command.command_id;
        saveProvision(deviceId, {...operation, commandId});
    }
    button.textContent = 'Đang chờ agent…';
    progress.textContent = 'Đã gửi yêu cầu. Đang chờ agent xác nhận, tối đa 65 giây.';
    await waitForCommandCompletion(commandId, deviceId);
    progress.textContent = 'Agent đã xác nhận. Đang đồng bộ trạng thái.';
    ({device} = await backend.device(deviceId));
    if (!device?.provisioned) throw new Error('Agent đã xác nhận nhưng trạng thái chưa đồng bộ. Chọn Kiểm tra lại để cập nhật.');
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
        await provisionDevice(deviceId, name, button, progress);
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

async function removeDeviceFromDashboard(button) {
    const id = button.dataset.deviceId;
    if (!id || pendingDeletes.has(id) || !window.confirm(`Xoá thiết bị ${id} khỏi danh sách?`)) return;

    const status = $('#deviceDeleteStatus');
    pendingDeletes.add(id);
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    if (status) status.textContent = 'Đang xoá thiết bị…';

    try {
        let result;
        try {
            result = await backend.deleteDevice(id);
        } catch (error) {
            if (error.status && error.status < 500 && error.status !== 404) throw error;
            if (status) status.textContent = 'Đang kiểm tra kết quả xoá…';
            try {
                await backend.device(id, {cache: 'no-store'});
            } catch (lookupError) {
                if (lookupError.status === 404) result = {deleted: true};
            }
            if (!result) throw new Error('Chưa xác nhận được kết quả xoá. Hãy làm mới danh sách trước khi thử lại.');
        }
        if (result?.deleted !== true) throw new Error('Máy chủ chưa xác nhận đã xoá thiết bị.');
    } catch (error) {
        if (status) status.textContent = '';
        window.alert(error?.message || 'Không xoá được thiết bị.');
        return;
    } finally {
        pendingDeletes.delete(id);
        button.disabled = false;
        button.removeAttribute('aria-busy');
    }

    // A poll started before the delete can still contain the old row.
    ++refreshSequence;
    ($('#refreshButton') || $('#autoSyncLabel'))?.removeAttribute('aria-busy');
    state.devices = state.devices.filter(device => device.id !== id);
    renderDevices();
    if (status) status.textContent = 'Đã xoá thiết bị khỏi danh sách.';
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
    if (['/', '/dashboard'].includes(location.pathname)) return '';
    if (location.pathname === '/devices' && ['monitoring', 'rover_monitoring'].includes(new URLSearchParams(location.search).get('type'))) return '?device_type=monitoring';
    if (state.query) params.set('q', state.query);
    if (state.statusFilter) params.set('status_filter', state.statusFilter);
    if (state.networkId) params.set('network_id', state.networkId);
    if (state.groupId) params.set('group_id', state.groupId);
    params.set('device_type', 'fixed_base');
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
    if (location.pathname === '/devices' && !['monitoring', 'rover_monitoring'].includes(new URLSearchParams(location.search).get('type'))) {
        state.devices = state.devices.filter(device => device.provisioned);
    }
    state.page = Math.min(state.page, Math.max(1, Math.ceil(state.devices.length / state.pageSize)));
    const syncTime = `Đồng bộ lúc ${new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}`;
    if ($('#lastUpdated')) $('#lastUpdated').textContent = syncTime;
    if ($('#overviewLastUpdated')) $('#overviewLastUpdated').textContent = syncTime;
    renderDevices();
    await refreshOpenHealth();
}

async function refresh() {
    const sequence = ++refreshSequence;
    const deviceView = ['/', '/dashboard', '/devices'].includes(location.pathname);
    const refreshIndicator = $('#refreshButton') || $('#autoSyncLabel');
    refreshIndicator?.setAttribute('aria-busy', 'true');
    const query = deviceFilterQuery();
    const [devicesResult, healthResult] = await Promise.allSettled([
        deviceView ? backend.devices(query) : Promise.resolve(null),
        backend.health(),
    ]);
    try {
        if (sequence !== refreshSequence) return;
        if (healthResult.status === 'fulfilled') renderControlHealth(healthResult.value, true);
        else renderControlHealth(null, false);
        if (deviceView) await renderDeviceRefresh(devicesResult);
    } finally {
        if (sequence === refreshSequence) refreshIndicator?.removeAttribute('aria-busy');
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
    const {user} = await backend.currentUser();
    state.user = user;
    await mountDashboard();
    document.getElementById('auth-loading').remove();
    renderAccount(user);
    initThemeToggle();
    bindMobileBase();
    document.addEventListener('connect:route-mounted', (event) => {
        if (event.detail?.pathname === '/mobile-base') bindMobileBase();
        if (['/devices', '/dashboard', '/'].includes(event.detail?.pathname)) refresh().catch(showDeviceError);
    });
    $('#overviewRefreshButton')?.addEventListener('click', refresh);
    function showPendingPi() {
        const panel = $('#pendingPiCard');
        panel?.scrollIntoView({block: 'nearest'});
        panel?.focus({preventScroll: true});
    }
    $('#overviewPairingBtn')?.addEventListener('click', showPendingPi);
    $('#overviewAddAgentBtn')?.addEventListener('click', showPendingPi);
    document.addEventListener('click', async (event) => {
        const navLink = event.target.closest('[data-nav-href]');
        if (!navLink || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || navLink.target === '_blank') return;
        const href = navLink.dataset.navHref || navLink.getAttribute('href');
        if (!href) return;
        const target = new URL(href, location.href);
        if (target.origin !== location.origin || !['/', '/dashboard', '/devices', '/mobile-base', '/management'].includes(target.pathname)) return;
        event.preventDefault();
        if (target.pathname === '/mobile-base') {
            const nextUrl = `${target.pathname}${target.search}${target.hash}`;
            if (location.pathname + location.search + location.hash !== nextUrl) history.pushState({view: 'mobile-base'}, '', nextUrl);
        } else {
            const targetView = target.pathname === '/devices' ? 'devices'
                : target.pathname === '/management' ? 'projects' : 'overview';
            await navigateView(targetView, loadAudit);
        }
        window.dispatchEvent(new Event('connect:navigate'));
    });
    bindDeviceActions((deviceId) => openShellWindow(deviceId, state.devices), openProvision, openInventory, openHealth, openTags, (deviceId) => openManageDevice(deviceId).catch((error) => window.alert(error.message)));
    bindManagement(refresh);
    $('#roverCreateDevice')?.addEventListener('change', syncRoverCreateFields);
    $('#roverCreateForm')?.addEventListener('submit', submitRoverCreate);
    $('#roverResetForm')?.addEventListener('submit', (event) => submitResetDialog('rover', event));
    $('#agentResetForm')?.addEventListener('submit', (event) => submitResetDialog('agent', event));
    $('#baseRestartForm')?.addEventListener('submit', submitBaseRestart);
    $('#resetAgentFromManage')?.addEventListener('click', () => {
        const deviceId = state.managingDeviceId;
        if (!deviceId) return;
        $('#manageDeviceDialog')?.close();
        openResetDialog('agent', deviceId);
    });
    document.addEventListener('click', (event) => {
        if (event.target.closest('#refreshButton')) refresh().catch(showDeviceError);
        const setupPi = event.target.closest('[data-action="pair-pi"]');
        if (setupPi && !setupPi.disabled) openPairing(setupPi.dataset.deviceId);
        if (event.target.closest('[data-action="create-rover"]')) openRoverCreate();
        const setupButton = event.target.closest('[data-action="setup-rover"]');
        if (setupButton && !setupButton.disabled && openRoverCreate()) {
            $('#roverCreateDevice').value = setupButton.dataset.deviceId;
            void syncRoverCreateFields().catch(() => {});
        }
        const resetButton = event.target.closest('[data-action="reset-rover"]');
        if (resetButton) openResetDialog('rover', resetButton.dataset.deviceId);
        const restartBaseButton = event.target.closest('[data-action="restart-base"]');
        if (restartBaseButton && !restartBaseButton.disabled) openBaseRestart(restartBaseButton.dataset.deviceId);
        const deleteDeviceButton = event.target.closest('[data-action="delete-device"]');
        if (deleteDeviceButton) void removeDeviceFromDashboard(deleteDeviceButton);
    });
    $('#cancelProvision')?.addEventListener('click', closeProvision);
    $('#provisionDialog')?.addEventListener('cancel', closeProvision);
    $('#provisionForm')?.addEventListener('submit', submitProvision);
    $('#tagsForm')?.addEventListener('submit', (event) => saveTags(event, refresh));
    document.addEventListener('click', (event) => {
        const button = event.target.closest('[data-close-dialog]');
        const dialog = button && document.getElementById(button.dataset.closeDialog);
        if (dialog?.id === 'pairingDialog' && $('#pairingForm')?.getAttribute('aria-busy') === 'true') return;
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
    document.querySelectorAll('[data-device-type]').forEach((button) => button.addEventListener('click', () => {
        const type = button.dataset.deviceType;
        const url = new URL(location.href);
        url.pathname = '/devices';
        if (type === 'monitoring') url.searchParams.set('type', type);
        else url.searchParams.delete('type');
        history.replaceState({view: 'devices'}, '', url.toString());
        state.page = 1;
        window.dispatchEvent(new Event('connect:navigate'));
    }));
    $('#monitorOtaForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const device = monitoringOtaDevice;
        const submit = $('#monitorOtaSubmit');
        if (!device || submit.disabled) return;
        const form = event.currentTarget;
        const body = new FormData(form);
        const status = $('#monitorOtaStatus');
        submit.disabled = true;
        form.setAttribute('aria-busy', 'true');
        status.textContent = 'Đang gửi firmware qua MQTT…';
        try {
            const result = device.device_type === 'water_level'
                ? await backend.updateWaterFirmware(device.id, body)
                : await backend.updateRoverFirmware(device.id);
            status.textContent = `Đã gửi ${result.version}. Đang chờ ESP32 xác nhận…`;
            await waitForCommand(result.command_id, {timeoutMs: 90000});
            status.textContent = `ESP32 đã xác nhận cài đặt ${result.version} và sẽ khởi động lại.`;
            await refresh();
        } catch (error) {
            status.textContent = error.message;
        } finally {
            submit.disabled = false;
            form.removeAttribute('aria-busy');
        }
    });
    let sensorConfigDeviceId = null;
    $('#sensorAltTls')?.addEventListener('change', (event) => {
        const portInput = $('#sensorAltPort');
        if (!portInput) return;
        const tls = event.target.value === '1';
        const val = portInput.value.trim();
        if (tls && (!val || val === '1883')) portInput.value = '8883';
        else if (!tls && (!val || val === '8883')) portInput.value = '1883';
    });
    $('#sensorConfigForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!sensorConfigDeviceId) return;
        const submit = $('#saveSensorConfigButton');
        const err = $('#sensorConfigError');
        err.hidden = true;
        submit.disabled = true;
        try {
            const payload = {
                mqtt_host_alt: $('#sensorAltHost').value.trim(),
                mqtt_port_alt: $('#sensorAltPort').value.trim(),
                mqtt_tls_alt: $('#sensorAltTls').value === '1',
                mqtt_user_alt: $('#sensorAltUser').value.trim(),
                mqtt_pass_alt: $('#sensorAltPass').value,
                mqtt_interval: $('#sensorIntervalInput').value.trim(),
                level_offset_m: $('#sensorOffsetInput').value.trim(),
            };
            await backend.saveSensorConfig(sensorConfigDeviceId, payload);
            $('#sensorConfigDialog').close();
            await refresh();
        } catch (error) {
            err.textContent = error.message;
            err.hidden = false;
        } finally {
            submit.disabled = false;
        }
    });
    $('#monitoringPanel')?.addEventListener('click', async (event) => {
        const sensorBtn = event.target.closest('[data-action="sensor-config"]');
        if (sensorBtn) {
            const device = state.devices.find(item => item.id === sensorBtn.dataset.deviceId);
            if (!device) return;
            sensorConfigDeviceId = device.id;
            const cfg = device.inventory?.sensor_config || {};
            $('#sensorConfigTitle').textContent = `Cấu hình · ${device.name || device.id}`;
            $('#sensorAltHost').value = cfg.mqtt_host_alt ?? 'aitogy.click';
            $('#sensorAltPort').value = cfg.mqtt_port_alt ?? '1883';
            $('#sensorAltTls').value = cfg.mqtt_tls_alt ? '1' : '0';
            $('#sensorAltUser').value = cfg.mqtt_user_alt ?? '';
            $('#sensorAltPass').value = '';
            $('#sensorIntervalInput').value = cfg.mqtt_interval ?? '';
            $('#sensorOffsetInput').value = cfg.level_offset_m ?? '';
            $('#sensorConfigError').hidden = true;
            $('#sensorConfigDialog').showModal();
            return;
        }
        const ota = event.target.closest('[data-action="monitor-ota"], [data-action="water-ota-key"]');
        if (ota) {
            if ($('#monitorOtaSubmit').disabled) return;
            if (ota.dataset.action === 'water-ota-key') {
                try {
                    const {command_key} = await backend.waterOtaKey(ota.dataset.deviceId);
                    await navigator.clipboard.writeText(`OTA KEY ${command_key}`);
                    window.alert('Đã sao chép lệnh. Dán lệnh vào cổng serial của đúng ESP32. Sau heartbeat tiếp theo có thể mở OTA.');
                } catch (error) {
                    window.alert(error.message);
                }
                return;
            }
            const device = state.devices.find(item => item.id === ota.dataset.deviceId);
            if (!device) return;
            monitoringOtaDevice = device;
            const water = device.device_type === 'water_level';
            $('#monitorOtaForm').reset();
            $('#monitorWaterFiles').hidden = !water;
            $('#monitorOtaFile').disabled = $('#monitorOtaVersion').disabled = !water;
            $('#monitorOtaDevice').textContent = `${device.name || device.id} · ${device.id}`;
            $('#monitorOtaStatus').textContent = water ? 'ESP32 sẽ khởi động lại sau khi cài đặt.' : 'Cài bản Rover mới nhất. ESP32 sẽ khởi động lại sau khi cài đặt.';
            $('#monitorOtaDialog').showModal();
            return;
        }
        const project = event.target.closest('[data-monitor-project]');
        if (project) {
            state.monitorProject = project.dataset.monitorProject || null;
            renderDevices();
            $('#monitoringHeading')?.focus();
        }
        if (event.target.closest('[data-monitor-retry]')) refresh().catch(showDeviceError);
    });
    $('#deviceList')?.addEventListener('click', (event) => {
        if (event.target.closest('#retryDevices')) refresh().catch(showDeviceError);
        if (!event.target.closest('#clearDeviceFilters')) return;
        window.clearTimeout(state.searchTimer);
        state.query = $('#deviceSearch').value = '';
        state.statusFilter = $('#statusFilter').value = '';
        const network = $('#networkFilter');
        network.value = '';
        network.dispatchEvent(new Event('change'));
        $('#deviceSearch').focus();
    });
    $('#exportAudit')?.addEventListener('click', async () => {
        const button = $('#exportAudit');
        button.disabled = true;
        try {
            const token = getToken();
            const response = await backend.exportAudit(token);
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
    document.addEventListener('click', (event) => {
        const logoutBtn = event.target.closest('#logoutButton, .logout-button');
        if (!logoutBtn) return;
        if (!window.confirm('Bạn có chắc muốn đăng xuất khỏi Aitogy Connect?')) return;
        logoutBtn.disabled = true;
        logoutBtn.setAttribute('aria-busy', 'true');
        clearToken().catch(() => {});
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
    }, 5000);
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
