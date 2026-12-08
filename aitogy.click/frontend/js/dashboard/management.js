import { backend, waitForCommand } from '../api.js';
import { $, escapeHtml, state } from './state.js';
import { fetchGroups } from './workspace.js';

let managingBusy = false;

function setOptions(select, items, emptyLabel, selected = '') {
    if (!select) return;
    select.innerHTML = '';
    const empty = document.createElement('option');
    empty.value = '';
    empty.textContent = emptyLabel;
    select.append(empty);
    for (const item of items) {
        const option = document.createElement('option');
        option.value = item.id;
        option.textContent = item.name;
        select.append(option);
    }
    select.value = selected;
}

function setError(id, message = '') {
    const error = $(`#${id}`);
    if (!error) return;
    error.textContent = message;
    error.hidden = !message;
}

export async function openManageDevice(deviceId) {
    if (managingBusy) return;
    state.managingDeviceId = deviceId;
    setError('manageDeviceError');
    const dialog = $('#manageDeviceDialog');
    const device = await backend.device(deviceId);
    const item = device.device || {};
    const isRover = item.device_type === 'rover_monitoring';
    $('#manageRoverSection').hidden = !isRover;
    $('#unbindDevice').hidden = isRover;
    $('#manageRoverSection').querySelectorAll('input').forEach((input) => { input.disabled = !isRover; });
    $('#roverFirmwareStatus').hidden = true;
    $('#manageDeviceTitle').textContent = `Quản lý · ${item.name || deviceId}`;
    $('#manageDeviceName').value = item.name || '';
    if (isRover) {
        const config = await backend.roverNtrip(deviceId);
        if (state.managingDeviceId !== deviceId) return;
        $('#manageDeviceName').value = config.name || item.name || '';
        $('#roverNtripHost').value = config.host || '';
        $('#roverNtripPort').value = config.port || 2101;
        $('#roverNtripUsername').value = config.username || '';
        $('#roverNtripMountpoint').value = config.mountpoint || '';
        $('#roverNtripPassword').value = '';
        $('#roverNtripPasswordState').textContent = config.password_configured ? 'Mật khẩu đã được lưu.' : 'Chưa có mật khẩu được lưu.';
    }
    let groups = state.groups;
    if (item.group?.network_id) groups = await fetchGroups(item.group.network_id);
    setOptions($('#manageDeviceGroup'), groups, 'Chưa phân vào cụm', item.group_id || '');
    if (state.managingDeviceId !== deviceId) return;
    dialog?.showModal();
}

export async function saveDeviceName(event, refresh) {
    event.preventDefault();
    if (managingBusy || !state.managingDeviceId) return;
    const deviceId = state.managingDeviceId;
    const name = $('#manageDeviceName').value.trim();
    if (!name) return setError('manageDeviceError', 'Bạn cần nhập tên thiết bị.');
    const form = $('#manageDeviceForm');
    const button = form.querySelector('[type="submit"]');
    const controls = [...form.querySelectorAll('input, select, button')];
    const previousDisabled = controls.map((control) => control.disabled);
    const idleLabel = button.textContent;
    managingBusy = true;
    controls.forEach(control => { control.disabled = true; });
    button.textContent = 'Đang chờ agent…';
    form.setAttribute('aria-busy', 'true');
    setError('manageDeviceError');
    let completed = false;
    try {
        const isRover = !$('#manageRoverSection').hidden;
        const command = isRover
            ? await backend.saveRoverNtrip(deviceId, {
                name,
                host: $('#roverNtripHost').value.trim(),
                port: Number($('#roverNtripPort').value),
                username: $('#roverNtripUsername').value.trim(),
                password: $('#roverNtripPassword').value,
                mountpoint: $('#roverNtripMountpoint').value.trim(),
            })
            : await backend.renameDevice(deviceId, name);
        await waitForCommand(command.command_id);
        if (!isRover) {
            const {device} = await backend.device(deviceId);
            if (device?.name !== name) throw new Error('Agent đã xác nhận nhưng tên chưa đồng bộ. Vui lòng làm mới trạng thái.');
        }
        completed = true;
    } catch (error) {
        setError('manageDeviceError', error.message);
    } finally {
        managingBusy = false;
        controls.forEach((control, index) => { control.disabled = previousDisabled[index]; });
        button.textContent = idleLabel;
        form.removeAttribute('aria-busy');
    }
    if (completed) {
        $('#manageDeviceDialog').close();
        await refresh();
    }
}

export async function moveDevice(refresh) {
    if (managingBusy || !state.managingDeviceId) return;
    const groupId = $('#manageDeviceGroup').value;
    if (!groupId) return setError('manageDeviceError', 'Hãy chọn cụm đích trước.');
    try {
        await backend.placeDevice(state.managingDeviceId, groupId);
        $('#manageDeviceDialog').close();
        await refresh();
    } catch (error) {
        setError('manageDeviceError', error.message);
    }
}

export async function unbindDevice(refresh) {
    if (managingBusy || !state.managingDeviceId || !window.confirm('Gỡ liên kết agent này và thu hồi thông tin xác thực?')) return;
    try {
        await backend.removeDevice(state.managingDeviceId);
        $('#manageDeviceDialog').close();
        await refresh();
    } catch (error) {
        setError('manageDeviceError', error.message);
    }
}

export function openPairing() {
    setError('pairingError');
    $('#pairingResult').hidden = true;
    setOptions($('#pairingNetwork'), state.networks, 'Chọn một dự án', state.networkId);
    setOptions($('#pairingGroup'), state.groups, 'Chọn một cụm', state.groupId);
    $('#pairingDialog')?.showModal();
}

export async function loadPairingGroups() {
    const networkId = $('#pairingNetwork').value;
    try {
        const groups = networkId ? await fetchGroups(networkId) : [];
        setOptions($('#pairingGroup'), groups, 'Chọn một cụm');
    } catch (error) {
        setError('pairingError', error.message);
    }
}

export async function createPairing(event) {
    event.preventDefault();
    const networkId = $('#pairingNetwork').value;
    const groupId = $('#pairingGroup').value;
    if (!networkId || !groupId) return setError('pairingError', 'Hãy chọn cả dự án và cụm.');
    const button = $('#createPairingToken');
    button.disabled = true;
    setError('pairingError');
    try {
        const response = await backend.createPairingToken(networkId, groupId);
        const token = response.token || '';
        const shellToken = token.replaceAll("'", String.raw`'\''`);
        $('#pairingToken').value = token;
    $('#pairingCommand').value = `sudo install -d -m 0750 /agent_connect\nprintf '%s\\n' '${shellToken}' | sudo tee /agent_connect/pairing.token >/dev/null\nsudo chown "$(id -un)":"$(id -gn)" /agent_connect/pairing.token && sudo chmod 600 /agent_connect/pairing.token\nsudo systemctl restart agent_connect`;
        $('#pairingResult').hidden = false;
    } catch (error) {
        setError('pairingError', error.message);
    } finally {
        button.disabled = false;
    }
}

export async function loadAudit() {
    const list = $('#auditList');
    list.innerHTML = '<p class="feature-loading">Đang tải nhật ký hoạt động…</p>';
    const action = $('#auditAction').value.trim();
    try {
        const query = action ? `?limit=50&action=${encodeURIComponent(action)}` : '?limit=50';
        const response = await backend.auditEvents(query);
        const events = response.events || [];
        list.innerHTML = events.length ? events.map((event) => `<div class="audit-event"><strong>${escapeHtml(event.action)}</strong><span>${escapeHtml(event.actor_email || 'hệ thống')} · ${escapeHtml(event.created_at || '')}</span><span>${escapeHtml(event.device_id || 'không gian làm việc')} ${escapeHtml(JSON.stringify(event.metadata || {}))}</span></div>`).join('') : '<p class="feature-loading">Không có hoạt động phù hợp.</p>';
    } catch (error) {
        list.innerHTML = `<p class="feature-error">${escapeHtml(error.message)}</p>`;
    }
}

export function bindManagement(refresh) {
    $('#manageDeviceDialog')?.addEventListener('cancel', (event) => {
        if (managingBusy) event.preventDefault();
    });
    $('#manageDeviceForm')?.addEventListener('submit', (event) => saveDeviceName(event, refresh));
    $('#updateRoverFirmware')?.addEventListener('click', async (event) => {
        const button = event.currentTarget;
        if (managingBusy || !state.managingDeviceId) return;
        const status = $('#roverFirmwareStatus');
        button.disabled = true;
        status.hidden = false;
        status.classList.remove('is-warning');
        status.textContent = 'Đang gửi lệnh cập nhật…';
        try {
            const result = await backend.updateRoverFirmware(state.managingDeviceId);
            status.textContent = `Đã gửi firmware ${result.version} qua ${result.status}. Rover sẽ tự khởi động lại sau khi cài đặt.`;
        } catch (error) {
            status.classList.add('is-warning');
            status.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });
    $('#openRoverFirmware')?.addEventListener('click', async () => {
        const status = $('#roverFirmwareUploadStatus');
        status.hidden = false;
        status.textContent = 'Đang kiểm tra firmware hiện tại…';
        try {
            const latest = await backend.roverFirmwareLatest();
            status.textContent = latest.version ? `Bản đang phát hành: ${latest.version}` : 'Chưa có firmware Rover được tải lên.';
        } catch (error) {
            status.textContent = error.message;
        }
        $('#roverFirmwareDialog').showModal();
    });
    $('#roverFirmwareForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const button = $('#uploadRoverFirmware');
        const status = $('#roverFirmwareUploadStatus');
        const file = $('#roverFirmwareFile').files[0];
        if (!file) return;
        const data = new FormData();
        data.set('version', $('#roverFirmwareVersion').value.trim());
        data.set('firmware', file);
        button.disabled = true;
        form.setAttribute('aria-busy', 'true');
        status.hidden = false;
        status.textContent = 'Đang tải firmware lên…';
        try {
            const result = await backend.uploadRoverFirmware(data);
            status.textContent = `Đã tải firmware ${result.firmware.version} lên. Có thể chọn từng Rover để cập nhật.`;
            $('#roverFirmwareFile').value = '';
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = false;
            form.removeAttribute('aria-busy');
        }
    });
    $('#moveDevice')?.addEventListener('click', () => moveDevice(refresh));
    $('#unbindDevice')?.addEventListener('click', () => unbindDevice(refresh));
    $('#openPairing')?.addEventListener('click', openPairing);
    $('#pairingNetwork')?.addEventListener('change', loadPairingGroups);
    $('#pairingForm')?.addEventListener('submit', createPairing);
    $('#copyPairingToken')?.addEventListener('click', async () => {
        await navigator.clipboard?.writeText($('#pairingToken').value);
    });
    $('#loadAudit')?.addEventListener('click', loadAudit);
}
