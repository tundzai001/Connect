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
    const networkId = item.network_id || item.group?.network_id;
    const monitoring = ['monitoring', 'rover_monitoring'].includes(new URLSearchParams(globalThis.location?.search).get('type'));
    const placementOnly = monitoring && !isRover;
    const projectSelect = $('#manageDeviceProject');
    if (projectSelect) {
        $('#manageDeviceProjectField').hidden = !monitoring;
        $('#manageDeviceForm').querySelector('[type="submit"]').hidden = placementOnly;
        $('#manageDeviceName').readOnly = placementOnly;
        setOptions(projectSelect, state.networks.filter(network => ['owner', 'admin'].includes(network.role)
            || ['owner', 'admin'].includes(state.user?.role)), 'Chọn dự án', networkId || '');
    }
    $('#manageRoverSection').hidden = !isRover;
    $('#unbindDevice').hidden = isRover || placementOnly;
    $('#manageRoverSection').querySelectorAll('input, select').forEach((input) => { input.disabled = !isRover; });
    $('#roverFirmwareStatus').hidden = true;
    $('#manageDeviceTitle').textContent = `Quản lý · ${item.name || deviceId}`;
    $('#manageDeviceName').value = item.name || '';
    if (!isRover && projectSelect) $('#manageDeviceForm').querySelector('[type="submit"]').disabled = placementOnly;
    if (isRover) {
        const config = await backend.roverNtrip(deviceId);
        if (state.managingDeviceId !== deviceId) return;
        $('#manageDeviceName').value = config.name || item.name || '';
        $('#roverWebsocketUrl').value = config.websocket_base_url || 'wss://connect.aitogy.com:443';
        $('#roverNtripHost').value = config.host || '';
        $('#roverNtripPort').value = config.port || 2101;
        $('#roverNtripUsername').value = config.username || '';
        $('#roverNtripMountpoint').value = config.mountpoint || '';
        $('#roverNtripPassword').value = '';
        if ($('#roverNtripVersion')) {
            $('#roverNtripVersion').value = config.ntrip_version || '1.0';
            $('#roverNtripDataHost').value = config.data_host || '';
            $('#roverNtripDataTls').value = config.data_tls ? 'tls' : 'tcp';
            $('#roverNtripDataPort').value = config.data_port || 1883;
            $('#roverNtripDataUsername').value = config.data_username || '';
            $('#roverNtripDataTopic').value = config.data_topic || '';
            $('#roverNtripDataPassword').value = '';
            $('#roverNtripDataState').textContent = config.data_password_configured ? 'Đã lưu mật khẩu MQTT.' : '';
            const control = item.inventory?.transport_status?.mqtt_broker;
            $('#roverNtripControl').textContent = control || 'Theo cấu hình thiết bị';
            const canManage = ['owner', 'admin'].includes(state.user?.role)
                || ['owner', 'admin'].includes(state.networks.find((network) => network.id === networkId)?.role);
            $('#manageRoverSection').querySelectorAll('input, select').forEach((control) => { control.disabled = !canManage; });
            $('#manageDeviceForm').querySelector('[type="submit"]').disabled = !canManage;
            $('#roverNtripPermission').hidden = canManage;
        }
        $('#roverNtripPasswordState').textContent = config.password_configured ? 'Mật khẩu đã được lưu.' : 'Chưa có mật khẩu được lưu.';
    }
    const groups = networkId ? await fetchGroups(networkId) : monitoring ? [] : state.groups;
    if (state.managingDeviceId !== deviceId) return;
    setOptions($('#manageDeviceGroup'), groups, 'Chưa phân vào cụm', item.group_id || '');
    const groupField = $('#manageDeviceGroupField');
    if (groupField) groupField.hidden = monitoring && !groups.length;
    if ($('#moveDevice')) $('#moveDevice').disabled = false;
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
                websocket_base_url: $('#roverWebsocketUrl').value.trim(),
                host: $('#roverNtripHost').value.trim(),
                port: Number($('#roverNtripPort').value),
                username: $('#roverNtripUsername').value.trim(),
                password: $('#roverNtripPassword').value,
                mountpoint: $('#roverNtripMountpoint').value.trim(),
                ...($('#roverNtripVersion') ? {
                    ntrip_version: $('#roverNtripVersion').value,
                    data_host: $('#roverNtripDataHost').value.trim(),
                    data_tls: $('#roverNtripDataTls').value === 'tls',
                    data_port: Number($('#roverNtripDataPort').value || 1883),
                    data_username: $('#roverNtripDataUsername').value.trim(),
                    data_password: $('#roverNtripDataPassword').value,
                    data_topic: $('#roverNtripDataTopic').value.trim(),
                } : {}),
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
    const groupField = $('#manageDeviceGroupField');
    const groupId = groupField?.hidden ? null : $('#manageDeviceGroup').value;
    const projectField = $('#manageDeviceProjectField');
    const networkId = projectField && !projectField.hidden ? $('#manageDeviceProject').value : undefined;
    if (!groupId && !networkId) return setError('manageDeviceError', 'Hãy chọn dự án hoặc cụm đích.');
    if (groupField && !groupField.hidden && !groupId) return setError('manageDeviceError', 'Hãy chọn cụm đích.');
    try {
        if (networkId) await backend.placeDevice(state.managingDeviceId, groupId, networkId);
        else await backend.placeDevice(state.managingDeviceId, groupId);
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

let pairingDeviceId = null;
let pairingGroupsReady = false;
let pairingGroupLoad = 0;

function syncPairingRole() {
    const monitoring = $('#pairingRole').value === 'environment_monitoring';
    $('#pairingPlacement').hidden = !monitoring;
    $('#pairingNetwork').disabled = !monitoring;
    $('#pairingGroup').disabled = !monitoring || $('#pairingGroupField').hidden;
    $('#pairingResult').hidden = true;
    $('#createPairingToken').disabled = monitoring && Boolean($('#pairingNetwork').value) && !pairingGroupsReady;
}

export function openPairing(deviceId) {
    if ($('#pairingForm')?.getAttribute?.('aria-busy') === 'true') return;
    const device = typeof deviceId === 'string' ? state.devices.find(item => item.id === deviceId) : null;
    pairingDeviceId = device?.id || null;
    setError('pairingError');
    $('#pairingResult').hidden = true;
    const role = $('#pairingRole');
    if (role) {
        role.value = '';
        const label = $('#pairingDeviceLabel');
        label.hidden = !device;
        label.textContent = device ? `${device.name || device.id} · ${device.id}` : '';
    }
    const allProjects = ['owner', 'admin'].includes(state.user?.role);
    setOptions($('#pairingNetwork'), state.networks.filter(project => allProjects
        || ['owner', 'admin'].includes(project.role)), 'Chọn một dự án', state.networkId);
    setOptions($('#pairingGroup'), state.groups, 'Chọn một cụm', state.groupId);
    if (role) {
        pairingGroupLoad++;
        pairingGroupsReady = Boolean($('#pairingNetwork').value);
        $('#pairingGroupField').hidden = !pairingGroupsReady || !state.groups.length;
        syncPairingRole();
    }
    $('#pairingDialog')?.showModal();
}

export async function loadPairingGroups() {
    const network = $('#pairingNetwork');
    const networkId = network.value;
    const group = $('#pairingGroup');
    const request = ++pairingGroupLoad;
    const field = $('#pairingGroupField');
    if (field) {
        pairingGroupsReady = false;
        field.hidden = true;
        syncPairingRole();
        setError('pairingError');
    }
    setOptions(group, [], 'Chọn một cụm');
    try {
        const groups = networkId ? await fetchGroups(networkId) : [];
        if (request !== pairingGroupLoad || network.value !== networkId) return;
        setOptions(group, groups, 'Chọn một cụm');
        if (field) {
            field.hidden = !groups.length;
            pairingGroupsReady = true;
            syncPairingRole();
        }
    } catch (error) {
        if (request === pairingGroupLoad && network.value === networkId) setError('pairingError', error.message);
    }
}

export async function createPairing(event) {
    event.preventDefault();
    const role = $('#pairingRole');
    const deviceType = role?.value;
    const requiresProject = deviceType !== 'fixed_base';
    if (role && !deviceType) return setError('pairingError', 'Hãy chọn chức năng.');
    const networkId = requiresProject ? $('#pairingNetwork').value : null;
    const groupRequired = requiresProject && !$('#pairingGroupField')?.hidden;
    const groupId = groupRequired ? $('#pairingGroup').value : null;
    if (requiresProject && !networkId) return setError('pairingError', 'Hãy chọn dự án.');
    if (requiresProject && role && !pairingGroupsReady) return;
    if (groupRequired && !groupId) return setError('pairingError', 'Hãy chọn cụm.');
    const button = $('#createPairingToken');
    const form = $('#pairingForm');
    form?.setAttribute('aria-busy', 'true');
    const controls = [role, $('#pairingNetwork'), $('#pairingGroup')].filter(Boolean);
    const previousDisabled = controls.map(control => control.disabled);
    button.disabled = true;
    setError('pairingError');
    $('#pairingResult').hidden = true;
    controls.forEach(control => { control.disabled = true; });
    try {
        const response = role
            ? await backend.createPairingToken(networkId, groupId, deviceType, pairingDeviceId)
            : await backend.createPairingToken(networkId, groupId);
        const token = response.token || '';
        const shellToken = token.replaceAll("'", String.raw`'\''`);
        $('#pairingToken').value = token;
        $('#pairingCommand').value = `sudo install -d -m 0750 /agent_connect\nprintf '%s\\n' '${shellToken}' | sudo tee /agent_connect/pairing.token >/dev/null\nsudo chown "$(id -un)":"$(id -gn)" /agent_connect/pairing.token && sudo chmod 600 /agent_connect/pairing.token\nsudo systemctl restart agent_connect`;
        $('#pairingResult').hidden = false;
    } catch (error) {
        setError('pairingError', error.message);
    } finally {
        button.disabled = false;
        controls.forEach((control, index) => { control.disabled = previousDisabled[index]; });
        form?.removeAttribute('aria-busy');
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

function formatFirmwareSize(size) {
    const bytes = Number(size) || 0;
    return bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(2)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
}

function formatFirmwareDate(value) {
    if (!value) return 'Không rõ thời điểm tải lên';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? 'Không rõ thời điểm tải lên' : date.toLocaleString('vi-VN');
}

export async function loadRoverFirmwareReleases() {
    const list = $('#roverFirmwareReleaseList');
    if (!list) return;
    list.innerHTML = '<p class="empty-state">Đang tải danh sách firmware…</p>';
    try {
        const response = await backend.roverFirmwareReleases();
        const releases = response.releases || [];
        $('#roverFirmwareReleaseCount').textContent = `${releases.length} phiên bản`;
        list.innerHTML = releases.length ? releases.map((release) => `
            <article class="firmware-release${release.is_latest ? ' is-latest' : ''}">
                <span class="firmware-release-icon" aria-hidden="true"><i class="bi bi-cpu"></i></span>
                <div class="firmware-release-main">
                    <div class="firmware-release-title"><strong>${escapeHtml(release.version)}</strong>${release.is_latest ? '<span class="firmware-latest-badge">Đang phát hành</span>' : ''}</div>
                    <span>${escapeHtml(formatFirmwareSize(release.size))} · ${escapeHtml(formatFirmwareDate(release.uploaded_at))}</span>
                    ${release.uploaded_by ? `<small>Tải lên bởi ${escapeHtml(release.uploaded_by)}</small>` : ''}
                </div>
                <div class="firmware-release-actions">
                <a class="secondary-button firmware-download" href="${escapeHtml(release.download_url)}" download="firmware-${escapeHtml(release.version)}.bin"><i class="bi bi-download" aria-hidden="true"></i><span>Tải xuống</span></a>
                    <button class="danger-button" type="button" data-delete-rover-release="${escapeHtml(release.version)}" aria-label="Xóa phiên bản ${escapeHtml(release.version)}">Xóa</button>
                </div>
            </article>`).join('') : '<p class="empty-state">Chưa có bản phát hành. Hãy đồng bộ kho firmware hoặc tải tệp lên.</p>';
    } catch (error) {
        $('#roverFirmwareReleaseCount').textContent = 'Không tải được';
        list.innerHTML = `<p class="empty-state firmware-load-error">${escapeHtml(error.message)}</p>`;
    }
}

async function loadBaseFirmwareRelease() {
    const list = $('#baseFirmwareReleaseList');
    if (!list) return;
    list.innerHTML = '<p class="empty-state">Đang tải firmware Base 4G…</p>';
    try {
        const response = await backend.baseFirmwareReleases();
        const releases = response.releases || [];
        $('#baseFirmwareReleaseCount').textContent = `${releases.length} phiên bản`;
        list.innerHTML = releases.length ? releases.map((release) => `
            <article class="firmware-release${release.is_latest ? ' is-latest' : ''}">
                <span class="firmware-release-icon" aria-hidden="true"><i class="bi bi-cpu"></i></span>
                <div class="firmware-release-main">
                    <div class="firmware-release-title"><strong>${escapeHtml(release.version)}</strong>${release.is_latest ? '<span class="firmware-latest-badge">Đang phát hành</span>' : ''}</div>
                    <span>${escapeHtml(formatFirmwareSize(release.size))} · ${escapeHtml(formatFirmwareDate(release.uploaded_at))}</span>
                </div>
                <div class="firmware-release-actions">
                    <a class="secondary-button firmware-download" href="${escapeHtml(release.usb_bundle_url || release.download_url)}" download="${release.usb_bundle_url ? `base-4g-${escapeHtml(release.version)}-usb.zip` : 'firmware.bin'}">
                        <i class="bi bi-download" aria-hidden="true"></i><span>${release.usb_bundle_url ? 'Tải bộ nạp USB (.zip)' : 'Tải firmware.bin'}</span>
                    </a>
                    <button class="danger-button" type="button" data-delete-base-release="${escapeHtml(release.version)}" aria-label="Xóa phiên bản ${escapeHtml(release.version)}">Xóa</button>
                </div>
            </article>`).join('') : '<p class="empty-state">Chưa có bản phát hành. Hãy đồng bộ kho firmware hoặc tải tệp lên.</p>';
    } catch (error) {
        $('#baseFirmwareReleaseCount').textContent = 'Không tải được';
        list.innerHTML = `<p class="empty-state firmware-load-error">${escapeHtml(error.message)}</p>`;
    }
}

function setFirmwareTab(target, updateUrl = false) {
    const selected = target === 'base4g' ? 'base4g' : 'rover';
    document.querySelectorAll('[data-firmware-tab]').forEach((tab) => {
        const active = tab.dataset.firmwareTab === selected;
        tab.classList.toggle('is-active', active);
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
    });
    document.querySelectorAll('[data-firmware-panel]').forEach((panel) => {
        panel.hidden = panel.dataset.firmwarePanel !== selected;
    });
    if (updateUrl) {
        const url = new URL(location.href);
        if (selected === 'base4g') url.searchParams.set('firmware_target', selected);
        else url.searchParams.delete('firmware_target');
        history.replaceState({...history.state, view: 'firmware'}, '', url.toString());
    }
    return selected;
}

async function selectFirmwareTab(target, updateUrl = false) {
    const selected = setFirmwareTab(target, updateUrl);
    if (selected === 'base4g') return loadBaseFirmwareRelease();
    return loadRoverFirmwareReleases();
}

export function loadFirmwarePage() {
    const target = new URL(location.href).searchParams.get('firmware_target');
    return selectFirmwareTab(target, false);
}

export function bindManagement(refresh) {
    $('#manageDeviceDialog')?.addEventListener('cancel', (event) => {
        if (managingBusy) event.preventDefault();
    });
    $('#manageDeviceProject')?.addEventListener('change', async (event) => {
        const project = event.currentTarget;
        const id = project.value;
        const field = $('#manageDeviceGroupField');
        const move = $('#moveDevice');
        move.disabled = true;
        field.hidden = true;
        setError('manageDeviceError');
        setOptions($('#manageDeviceGroup'), [], 'Chọn cụm đích');
        try {
            const groups = id ? await fetchGroups(id) : [];
            if (project.value !== id) return;
            field.hidden = !groups.length;
            move.disabled = !id;
            setOptions($('#manageDeviceGroup'), groups, 'Chọn cụm đích');
        } catch (error) {
            if (project.value === id) setError('manageDeviceError', error.message);
        }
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
            status.textContent = `Đã gửi ${result.version}. Đang chờ Rover xác nhận…`;
            await waitForCommand(result.command_id, {timeoutMs: 90000});
            status.textContent = `Rover đã xác nhận cài đặt ${result.version} và sẽ khởi động lại.`;
        } catch (error) {
            status.classList.add('is-warning');
            status.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });
    $('#refreshFirmwarePage')?.addEventListener('click', async (event) => {
        const button = event.currentTarget;
        if (button.disabled) return;
        const target = new URL(location.href).searchParams.get('firmware_target') === 'base4g' ? 'base4g' : 'rover';
        const label = target === 'base4g' ? 'Base 4G' : 'Rover Monitoring';
        const status = $('#firmwareSyncStatus');
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        status.hidden = false;
        status.textContent = `${label} · Đang kiểm tra kho firmware…`;
        try {
            const {updated} = await backend.syncFirmware(target);
            if (target === 'base4g') await loadBaseFirmwareRelease();
            else await loadRoverFirmwareReleases();
            status.textContent = `${label} · ${updated ? 'Đã đồng bộ bản phát hành.' : 'Đã kiểm tra kho firmware. Chưa có bản mới.'}`;
        } catch (error) {
            status.textContent = `${label} · ${error.message}`;
        } finally {
            button.disabled = false;
            button.removeAttribute('aria-busy');
        }
    });
    document.querySelectorAll('[data-firmware-tab]').forEach((tab) => {
        tab.addEventListener('click', () => { void selectFirmwareTab(tab.dataset.firmwareTab, true); });
        tab.addEventListener('keydown', (event) => {
            const tabs = [...document.querySelectorAll('[data-firmware-tab]')];
            const current = tabs.indexOf(tab);
            const next = event.key === 'ArrowRight' ? (current + 1) % tabs.length
                : event.key === 'ArrowLeft' ? (current - 1 + tabs.length) % tabs.length
                    : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
            if (next < 0) return;
            event.preventDefault();
            tabs[next].focus();
            void selectFirmwareTab(tabs[next].dataset.firmwareTab, true);
        });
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
            status.textContent = `Đã phát hành firmware ${result.firmware.version}. Có thể chọn Rover để cập nhật bản mới nhất.`;
            form.reset();
            await loadRoverFirmwareReleases();
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = false;
            form.removeAttribute('aria-busy');
        }
    });
    for (const target of ['base', 'rover']) {
        $(`#${target}FirmwareReleaseList`)?.addEventListener('click', async (event) => {
            const button = event.target.closest(`[data-delete-${target}-release]`);
            if (!button || button.disabled) return;
            const version = button.getAttribute(`data-delete-${target}-release`);
            const label = target === 'base' ? 'Base 4G' : 'Rover Monitoring';
            if (!window.confirm(`Xóa firmware ${label} ${version}? Bạn sẽ không thể tải lại bản này từ Connect.`)) return;
            button.disabled = true;
            button.textContent = 'Đang xóa…';
            try {
                if (target === 'base') {
                    await backend.deleteBaseFirmwareRelease(version);
                    await loadBaseFirmwareRelease();
                } else {
                    await backend.deleteRoverFirmwareRelease(version);
                    await loadRoverFirmwareReleases();
                }
            } catch (error) {
                const status = $(`#${target}FirmwareUploadStatus`);
                status.textContent = error.message;
                status.hidden = false;
                button.disabled = false;
                button.textContent = 'Xóa';
            }
        });
    }
    $('#baseFirmwareForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const button = $('#uploadBaseFirmware');
        const status = $('#baseFirmwareUploadStatus');
        const files = [...$('#baseFirmwareFiles').files];
        if (!files.length) return;
        const data = new FormData();
        data.set('version', $('#baseFirmwareVersion').value.trim());
        data.append('files', files[0], 'firmware.bin');
        button.disabled = true;
        form.setAttribute('aria-busy', 'true');
        status.hidden = false;
        status.textContent = 'Đang tải firmware Base 4G lên…';
        try {
            const result = await backend.uploadFirmware(data);
            status.textContent = result.message || `Đã phát hành firmware ${result.firmware.version}.`;
            form.reset();
            await loadBaseFirmwareRelease();
        } catch (error) {
            status.textContent = error.message || 'Không tải được firmware Base 4G.';
        } finally {
            button.disabled = false;
            form.removeAttribute('aria-busy');
        }
    });
    $('#moveDevice')?.addEventListener('click', () => moveDevice(refresh));
    $('#unbindDevice')?.addEventListener('click', () => unbindDevice(refresh));
    $('#pairingRole')?.addEventListener('change', syncPairingRole);
    $('#pairingNetwork')?.addEventListener('change', loadPairingGroups);
    $('#pairingGroup')?.addEventListener('change', () => { $('#pairingResult').hidden = true; });
    $('#pairingForm')?.addEventListener('submit', createPairing);
    $('#copyPairingToken')?.addEventListener('click', async () => {
        await navigator.clipboard?.writeText($('#pairingToken').value);
    });
    $('#loadAudit')?.addEventListener('click', loadAudit);
}
