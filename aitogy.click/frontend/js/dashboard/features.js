import { backend } from '../api.js';
import { $, escapeHtml, relativeTime, state } from './state.js';

function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes <= 0) return '—';
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    let amount = bytes;
    let unit = 0;
    while (amount >= 1024 && unit < units.length - 1) {
        amount /= 1024;
        unit += 1;
    }
    return `${amount >= 10 || unit === 0 ? Math.round(amount) : amount.toFixed(1)} ${units[unit]}`;
}

let healthPollTimer = null;

export function stopHealthPoll() {
    if (healthPollTimer) {
        clearInterval(healthPollTimer);
        healthPollTimer = null;
    }
}

function closeDialog(id) {
    if (id === 'healthDialog') stopHealthPoll();
    const dialog = $(`#${id}`);
    if (dialog?.open) dialog.close();
}

function finiteNumber(value) {
    if (value === null || value === undefined || value === '') return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
}

function healthLevel(value, warning, danger) {
    if (value === null) return {key: 'unknown', label: 'Chưa có dữ liệu'};
    if (value >= danger) return {key: 'danger', label: 'Nguy hiểm'};
    if (value >= warning) return {key: 'warning', label: 'Cần chú ý'};
    return {key: 'ok', label: 'Ổn định'};
}

function healthMeter(label, icon, value, unit, warning, danger, maximum = 100) {
    const level = healthLevel(value, warning, danger);
    const width = value === null ? 0 : Math.max(0, Math.min(100, value / maximum * 100));
    const display = value === null ? '—' : `${value.toFixed(1)}${unit}`;
    return `<article class="health-meter is-${level.key}">
        <div class="health-meter-head"><span><i class="bi bi-${escapeHtml(icon)}" aria-hidden="true"></i>${escapeHtml(label)}</span><strong>${escapeHtml(display)}</strong></div>
        <div class="health-track" role="meter" aria-label="${escapeHtml(label)}" aria-valuemin="0" aria-valuemax="${maximum}"${value === null ? '' : ` aria-valuenow="${value}"`}><span style="width:${width}%"></span></div>
        <small>${escapeHtml(level.label)}</small>
    </article>`;
}

function formatUptime(seconds) {
    const value = finiteNumber(seconds);
    if (value === null) return '—';
    const days = Math.floor(value / 86400);
    const hours = Math.floor((value % 86400) / 3600);
    const minutes = Math.floor((value % 3600) / 60);
    return [days && `${days} ngày`, hours && `${hours} giờ`, !days && `${minutes} phút`].filter(Boolean).join(' ');
}

function renderHealth(response) {
    const info = response.system_info || {};
    const cpu = finiteNumber(info.cpu?.usage_percent);
    const memory = finiteNumber(info.memory?.percent) ?? (() => {
        const free = finiteNumber(info.memory?.free_heap_bytes);
        const total = finiteNumber(info.memory?.total_heap_bytes);
        return free !== null && total > 0 ? Math.round((total - free) / total * 100) : null;
    })();
    const disk = finiteNumber(info.disk?.percent);
    const temperature = finiteNumber(info.temperature?.celsius);
    const hasTelemetry = [cpu, memory, disk, temperature].some((value) => value !== null);
    const statusClass = response.online ? 'is-online' : 'is-offline';
    const statusText = response.online ? 'Heartbeat bình thường' : 'Đã mất heartbeat';
    const interval = finiteNumber(response.heartbeat_interval_seconds) || 30;
    const staleAfter = finiteNumber(response.stale_after_seconds) || 90;
    const content = $('#healthContent');
    if (!content) return;
    const missing = hasTelemetry ? '' : '<p class="health-empty"><strong>Agent chưa gửi telemetry.</strong><span>Hãy cập nhật agent lên phiên bản mới; heartbeat kế tiếp sẽ có CPU, RAM, ổ cứng và nhiệt độ.</span></p>';
    const diskFact = (info.disk?.total_gb !== undefined && info.disk?.total_gb !== null)
        ? `<span><small>Dung lượng ổ</small><strong>${info.disk.used_gb ?? '—'} / ${info.disk.total_gb ?? '—'} GB</strong></span>`
        : '';
    const freqFact = info.cpu?.frequency_mhz
        ? `<span><small>Xung nhịp</small><strong>${info.cpu.frequency_mhz} MHz</strong></span>`
        : '';
    const voltFact = info.cpu?.core_volts
        ? `<span><small>Điện áp Pi</small><strong>${info.cpu.core_volts}V</strong></span>`
        : '';
    const roverFacts = info.ntrip
        ? `<span><small>NTRIP / RTCM</small><strong>${escapeHtml(info.ntrip.state || (info.ntrip.connected ? 'Đã kết nối' : 'Chưa kết nối'))} · ${Number(info.ntrip.correction_bytes || 0)} B</strong></span><span><small>Heap ESP32</small><strong>${escapeHtml(formatBytes(info.memory?.free_heap_bytes))} / ${escapeHtml(formatBytes(info.memory?.total_heap_bytes))}</strong></span><span><small>Tín hiệu mạng</small><strong>${escapeHtml(response.system_info?.rssi_dbm ?? '—')} dBm</strong></span>`
        : '';
    content.innerHTML = `<div class="health-overview ${statusClass}">
        <span class="health-live-dot" aria-hidden="true"></span>
        <div><strong>${escapeHtml(statusText)}</strong><small>Lần nhận gần nhất: ${escapeHtml(relativeTime(response.last_seen_at))}</small></div>
        <span class="health-state-pill">${response.online ? 'ONLINE' : 'OFFLINE'}</span>
    </div>
    ${missing}
    <div class="health-meter-grid">
        ${healthMeter('CPU', 'cpu', cpu, '%', 80, 95)}
        ${healthMeter('RAM', 'memory', memory, '%', 80, 95)}
        ${healthMeter('Ổ cứng', 'device-hdd', disk, '%', 85, 95)}
        ${healthMeter('Nhiệt độ', 'thermometer-half', temperature, '°C', 70, 80, 100)}
    </div>
    <div class="health-facts">
        <span><small>Uptime</small><strong>${escapeHtml(formatUptime(info.uptime_seconds))}</strong></span>
        ${diskFact}
        ${freqFact}
        ${voltFact}
        ${roverFacts}
        <span><small>Nhịp heartbeat</small><strong>${interval} giây</strong></span>
        <span><small>Ngưỡng offline</small><strong>${staleAfter} giây</strong></span>
    </div>
    <p class="feature-meta health-updated">Telemetry cập nhật ${escapeHtml(relativeTime(response.updated_at))}. Trạng thái offline sau ${Math.max(1, Math.round(staleAfter / interval))} heartbeat bị lỡ.</p>`;
}

async function loadHealth(deviceId) {
    const response = await backend.deviceHealth(deviceId);
    if (state.healthDeviceId === deviceId) renderHealth(response);
}

export async function openHealth(deviceId) {
    stopHealthPoll();
    state.healthDeviceId = deviceId;
    const device = state.devices.find((item) => item.id === deviceId);
    $('#healthTitle').textContent = `Sức khỏe agent · ${device?.name || deviceId}`;
    $('#healthContent').innerHTML = '<p class="feature-loading">Đang lấy telemetry mới nhất…</p>';
    const dialog = $('#healthDialog');
    if (dialog && !dialog.dataset.pollBound) {
        dialog.dataset.pollBound = 'true';
        dialog.addEventListener('close', stopHealthPoll);
        dialog.addEventListener('cancel', stopHealthPoll);
    }
    dialog?.showModal();
    try {
        await loadHealth(deviceId);
    } catch (error) {
        $('#healthContent').innerHTML = `<p class="feature-error">${escapeHtml(error.message)}</p>`;
    }
    stopHealthPoll();
    healthPollTimer = setInterval(async () => {
        const curDialog = $('#healthDialog');
        if (!curDialog?.open || state.healthDeviceId !== deviceId) {
            stopHealthPoll();
            return;
        }
        try {
            await loadHealth(deviceId);
        } catch (_) {
            // Keep existing UI on intermittent poll errors
        }
    }, 3000);
}

export async function refreshOpenHealth() {
    if (!$('#healthDialog')?.open || !state.healthDeviceId) return;
    try {
        await loadHealth(state.healthDeviceId);
    } catch (error) {
        $('#healthContent').innerHTML = `<p class="feature-error">${escapeHtml(error.message)}</p>`;
    }
}

function inventoryRows(inventory) {
    const fields = [
        ['Model', inventory.model],
        ['Số serial', inventory.serial_number],
        ['CPU', inventory.cpu_model],
        ['Số lõi CPU', inventory.cpu_cores],
        ['Bộ nhớ', formatBytes(inventory.ram_total_bytes)],
        ['Ổ đĩa gốc', formatBytes(inventory.root_fs_total_bytes)],
        ['Hệ điều hành', inventory.os_pretty_name || inventory.os_id],
        ['Phiên bản hệ điều hành', inventory.os_version],
        ['Kiến trúc', inventory.architecture],
        ['Kernel', inventory.kernel_version],
        ['Đồng bộ agent', inventory.is_synced === false ? `Lệch phiên bản agent: mới nhất ${inventory.expected_agent_version || '—'} · hiện tại ${inventory.agent_version || '—'}` : 'Đồng bộ'],
    ];
    return fields.map(([label, value]) => `<div class="detail-row"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value ?? '—')}</dd></div>`).join('');
}

export async function openInventory(deviceId) {
    const dialog = $('#inventoryDialog');
    const device = state.devices.find((item) => item.id === deviceId);
    $('#inventoryTitle').textContent = `Thông tin phần cứng · ${device?.name || deviceId}`;
    $('#inventoryContent').innerHTML = '<p class="feature-loading">Đang tải thông tin phần cứng…</p>';
    dialog?.showModal();
    try {
        const response = await backend.deviceInventory(deviceId);
        const inventory = {...response.inventory};
        inventory.architecture ||= device?.architecture;
        inventory.os_pretty_name ||= device?.platform;
        if (inventory.is_synced === undefined && device?.is_synced !== undefined) inventory.is_synced = device.is_synced;
        inventory.expected_agent_version ||= device?.expected_agent_version;
        const completeFields = ['model', 'cpu_model', 'ram_total_bytes', 'root_fs_total_bytes', 'os_pretty_name', 'kernel_version'];
        const isComplete = completeFields.filter((field) => inventory[field]).length >= 4;
        const notice = isComplete ? '' : '<p class="inventory-notice"><strong>Thông tin chưa đầy đủ.</strong> Agent này có thể đang dùng phiên bản cũ. Hãy cập nhật và khởi động lại <code>agent_connect</code>; heartbeat tiếp theo sẽ bổ sung dữ liệu.</p>';
        $('#inventoryContent').innerHTML = `${notice}<dl class="detail-list">${inventoryRows(inventory)}</dl><p class="feature-meta">Cập nhật ${escapeHtml(response.updated_at || 'chưa có dữ liệu')}</p>`;
    } catch (error) {
        $('#inventoryContent').innerHTML = `<p class="feature-error">${escapeHtml(error.message)}</p>`;
    }
}

export async function openTags(deviceId) {
    state.tagsDeviceId = deviceId;
    const device = state.devices.find((item) => item.id === deviceId);
    $('#tagsTitle').textContent = `Nhãn thiết bị · ${device?.name || deviceId}`;
    $('#tagsError').hidden = true;
    $('#tagsInput').value = Object.entries(device?.tags || {}).map(([key, value]) => `${key}=${value}`).join('\n');
    $('#tagsDialog')?.showModal();
    try {
        const response = await backend.deviceTags(deviceId);
        $('#tagsInput').value = Object.entries(response.tags || {}).map(([key, value]) => `${key}=${value}`).join('\n');
    } catch (error) {
        $('#tagsError').textContent = error.message;
        $('#tagsError').hidden = false;
    }
}

export async function saveTags(event, refresh) {
    event.preventDefault();
    if (!state.tagsDeviceId) return;
    const error = $('#tagsError');
    error.hidden = true;
    const tags = {};
    for (const line of $('#tagsInput').value.split('\n')) {
        const value = line.trim();
        if (!value) continue;
        const separator = value.indexOf('=');
        if (separator < 1) {
            error.textContent = 'Mỗi dòng cần có một nhãn theo dạng key=value.';
            error.hidden = false;
            return;
        }
        tags[value.slice(0, separator).trim()] = value.slice(separator + 1).trim();
    }
    const submit = $('#saveTagsButton');
    submit.disabled = true;
    try {
        await backend.saveDeviceTags(state.tagsDeviceId, tags);
        closeDialog('tagsDialog');
        await refresh();
    } catch (cause) {
        error.textContent = cause.message;
        error.hidden = false;
    } finally {
        submit.disabled = false;
    }
}

export function closeFeatureDialogs() {
    stopHealthPoll();
    closeDialog('healthDialog');
    closeDialog('inventoryDialog');
    closeDialog('tagsDialog');
}
