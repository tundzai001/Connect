import { espFacts, finiteNumber, formatBytes, formatUptime, isEsp, networkTypeLabel, protocolLabel, sensorAlertText, sensorFacts, serviceFacts } from './health.js';
import { backend } from '../api.js';
import { $, escapeHtml, relativeTime, state } from './state.js';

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

function renderHealth(response, device) {
    const info = response.system_info || {};
    const statusClass = response.online ? 'is-online' : 'is-offline';
    const statusText = response.online ? 'Heartbeat bình thường' : 'Đã mất heartbeat';
    const interval = finiteNumber(response.heartbeat_interval_seconds) || 30;
    const staleAfter = finiteNumber(response.stale_after_seconds) || 90;
    const content = $('#healthContent');
    if (!content) return;
    const header = `<div class="health-overview ${statusClass}">
        <span class="health-live-dot" aria-hidden="true"></span>
        <div><strong>${escapeHtml(statusText)}</strong><small>Lần nhận gần nhất: ${escapeHtml(relativeTime(response.last_seen_at))}</small></div>
        <span class="health-state-pill">${response.online ? 'ONLINE' : 'OFFLINE'}</span>
    </div>`;
    const sensors = sensorFacts(info);
    const cpu = finiteNumber(info.cpu?.usage_percent);
    const memory = finiteNumber(info.memory?.percent);
    const disk = finiteNumber(info.disk?.percent);
    const temperature = finiteNumber(info.temperature?.celsius);
    const hasTelemetry = [cpu, memory, disk, temperature].some((value) => value !== null);
    if (isEsp(device, info) || (sensors.length && !hasTelemetry)) {
        const baseFacts = sensors.length ? sensors : espFacts(info);
        const protocol = protocolLabel(device);
        const facts = protocol ? [...baseFacts, ['Giao thức', protocol]] : baseFacts;
        const values = facts.map(([label, value]) => `<span><small>${label}</small><strong>${escapeHtml(value)}</strong></span>`).join('');
        content.innerHTML = `${header}
            ${values ? `<div class="health-facts esp-facts">${values}</div>` : '<p class="health-empty">Đang chờ dữ liệu từ thiết bị.</p>'}
            <p class="feature-meta health-updated">${response.online ? 'Cập nhật' : 'Dữ liệu lần cuối'} · ${escapeHtml(relativeTime(response.updated_at || response.last_seen_at))}</p>`;
        return;
    }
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
    const network = networkTypeLabel(info);
    const protocol = protocolLabel(device);
    const networkFact = network && !sensors.some(([label]) => label === 'Đường truyền')
        ? `<span><small>Mạng</small><strong>${escapeHtml(network)}</strong></span>`
        : '';
    const protocolFact = protocol
        ? `<span><small>Giao thức</small><strong>${escapeHtml(protocol)}</strong></span>`
        : '';
    const sensorAlert = sensorAlertText(info);
    const sensorAlertFact = sensorAlert
        ? `<span><small>RS485</small><strong>${escapeHtml(sensorAlert)}</strong></span>`
        : '';
    const serviceList = serviceFacts(info, device);
    const hideStaleSensors = Boolean(sensorAlert) || serviceList.some(([, , isDown]) => isDown);
    const serviceFactHtml = serviceList
        .map(([name, text]) => `<span><small>${escapeHtml(name)}</small><strong>${escapeHtml(text)}</strong></span>`)
        .join('');
    content.innerHTML = `${header}
    ${missing}
    <div class="health-meter-grid">
        ${healthMeter('CPU', 'cpu', cpu, '%', 80, 95)}
        ${healthMeter('RAM', 'memory', memory, '%', 80, 95)}
        ${healthMeter('Ổ cứng', 'device-hdd', disk, '%', 85, 95)}
        ${healthMeter('Nhiệt độ', 'thermometer-half', temperature, '°C', 70, 80, 100)}
    </div>
    ${sensors.length && !hideStaleSensors ? `<div class="health-facts esp-facts">${sensors.map(([label, value]) => `<span><small>${label}</small><strong>${escapeHtml(value)}</strong></span>`).join('')}</div>` : ''}
    <div class="health-facts">
        <span><small>Uptime</small><strong>${escapeHtml(formatUptime(info.uptime_seconds))}</strong></span>
        ${sensorAlertFact}
        ${serviceFactHtml}
        ${networkFact}
        ${protocolFact}
        ${diskFact}
        ${freqFact}
        ${voltFact}
        <span><small>Nhịp heartbeat</small><strong>${interval} giây</strong></span>
        <span><small>Ngưỡng offline</small><strong>${staleAfter} giây</strong></span>
    </div>
    <p class="feature-meta health-updated">Telemetry cập nhật ${escapeHtml(relativeTime(response.updated_at))}. Trạng thái offline sau ${Math.max(1, Math.round(staleAfter / interval))} heartbeat bị lỡ.</p>`;
}

async function loadHealth(deviceId) {
    const response = await backend.deviceHealth(deviceId);
    if (state.healthDeviceId === deviceId) renderHealth(response, state.devices.find((item) => item.id === deviceId));
}

export async function openHealth(deviceId) {
    stopHealthPoll();
    state.healthDeviceId = deviceId;
    const device = state.devices.find((item) => item.id === deviceId);
    $('#healthTitle').textContent = `Sức khỏe thiết bị · ${device?.name || deviceId}`;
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

function roverIdentityRows(inventory) {
    const fields = [
        ['Tên Rover', inventory.name],
        ['Serial', inventory.serial || inventory.serial_number],
        ['Firmware', inventory.version || inventory.agent_version],
        ['Kênh đang dùng', inventory.transport_status?.active_channel],
    ].filter(([, value]) => value !== undefined && value !== null && value !== '');
    return fields.length
        ? `<dl class="detail-list">${fields.map(([label, value]) => `<div class="detail-row"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join('')}</dl>`
        : '';
}

function roverInventorySections(inventory) {
    const system = inventory.system_info || {};
    const nvs = system.nvs || {};
    const cellular = system.cellular || {};
    const ntrip = system.ntrip || {};
    const isRover = inventory.device_type === 'rover_monitoring' || nvs.inventory_supported || Boolean(system.ntrip);
    if (!isRover) return '';

    const networkFields = [
        ['MQTT sức khỏe và điều khiển', inventory.transport_status?.mqtt_broker],
        ['MQTT dữ liệu', system.data_mqtt?.host ? `${system.data_mqtt.tls ? 'TLS · ' : ''}${system.data_mqtt.host}:${system.data_mqtt.port} · ${system.data_mqtt.connected ? 'Đã kết nối' : 'Chưa kết nối'}` : system.data_mqtt?.rtcm_supported ? 'Đã tắt' : 'Theo firmware'],
        ['Phiên bản NTRIP', ntrip.version || '1.0'],
        ['Nhà mạng SIM', cellular.carrier],
        ['APN đang dùng', cellular.apn],
        ['Đường truyền', cellular.transport],
        ['NTRIP host / IP', ntrip.host],
        ['NTRIP port', ntrip.port],
        ['Mountpoint', ntrip.mountpoint],
        ['Trạng thái NTRIP / RTCM', ntrip.state || (ntrip.connected ? 'Đã kết nối' : 'Chưa kết nối')],
        ['RTCM đã nhận', ntrip.correction_bytes === undefined ? null : `${Number(ntrip.correction_bytes).toLocaleString('vi-VN')} byte`],
        ['Tài khoản NTRIP', ntrip.username_configured ? 'Đã cấu hình · đã ẩn' : 'Chưa cấu hình'],
        ['Mật khẩu NTRIP', ntrip.password_configured ? 'Đã cấu hình · đã ẩn' : 'Chưa cấu hình'],
    ];
    const network = `<dl class="detail-list rover-network-list">${networkFields.map(([label, value]) => `<div class="detail-row"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value ?? '—')}</dd></div>`).join('')}</dl>`;
    const entries = Array.isArray(nvs.entries) ? nvs.entries : null;
    const emptyNote = entries === null
        ? '<p class="inventory-notice"><strong>Chưa có bản đọc NVS.</strong> ESP32 cần firmware Rover có bật gửi inventory; Connect sẽ tự hiển thị sau heartbeat tiếp theo.</p>'
        : '';
    const rows = (entries || []).map((entry) => {
        const location = [entry.partition, entry.namespace, entry.key].filter(Boolean).join(' / ');
        const value = entry.redacted
            ? `Đã ẩn${entry.value_bytes === undefined ? '' : ` · ${entry.value_bytes} byte`}`
            : entry.value_bytes === undefined
                ? (typeof entry.value === 'object' ? JSON.stringify(entry.value) : String(entry.value ?? '—'))
                : `Dữ liệu nhị phân · ${entry.value_bytes} byte`;
        return `<article class="nvs-entry"><div class="nvs-entry-head"><code>${escapeHtml(location || '—')}</code><span>${escapeHtml(entry.type || '—')}</span></div><code class="nvs-entry-value">${escapeHtml(entry.read_error ? `Không đọc được: ${entry.read_error}` : value)}</code></article>`;
    }).join('');
    const nvsList = entries?.length
        ? `<div class="nvs-entry-list" role="region" aria-label="Danh sách namespace và key trong NVS" tabindex="0">${rows}</div>`
        : entries ? '<p class="feature-copy">Không tìm thấy key nào trong các phân vùng NVS.</p>' : '';

    return `<section class="rover-inventory-section" aria-labelledby="roverConfigHeading">
        <div class="rover-inventory-heading"><div><p class="dialog-kicker">KẾT NỐI THỰC TẾ</p><h3 id="roverConfigHeading">Cấu hình Rover</h3></div><span>${escapeHtml(String(entries?.length ?? 0))} key NVS</span></div>
        ${network}
        <div class="rover-inventory-heading nvs-heading"><div><p class="dialog-kicker">BỘ NHỚ THIẾT BỊ</p><h3>Danh sách NVS</h3></div><span>${nvs.inventory_supported ? 'Đã bật đọc NVS' : 'Chưa hỗ trợ'}</span></div>
        ${emptyNote}${nvsList}
        <p class="feature-meta">Giá trị mật khẩu, token, license và dữ liệu nhị phân được ẩn.</p>
    </section>`;
}

export async function openInventory(deviceId) {
    const dialog = $('#inventoryDialog');
    const device = state.devices.find((item) => item.id === deviceId);
    dialog?.classList.remove('is-rover-inventory');
    $('#inventoryTitle').textContent = `Thông tin thiết bị · ${device?.name || deviceId}`;
    $('#inventoryContent').innerHTML = '<p class="feature-loading">Đang tải thông tin thiết bị…</p>';
    dialog?.showModal();
    try {
        const response = await backend.deviceInventory(deviceId);
        const inventory = {...response.inventory};
        inventory.device_type ||= device?.device_type;
        inventory.architecture ||= device?.architecture;
        inventory.os_pretty_name ||= device?.platform;
        if (inventory.is_synced === undefined && device?.is_synced !== undefined) inventory.is_synced = device.is_synced;
        inventory.expected_agent_version ||= device?.expected_agent_version;
        const roverSections = roverInventorySections(inventory);
        const isRover = Boolean(roverSections);
        dialog?.classList.toggle('is-rover-inventory', isRover);
        const completeFields = ['model', 'cpu_model', 'ram_total_bytes', 'root_fs_total_bytes', 'os_pretty_name', 'kernel_version'];
        const isComplete = completeFields.filter((field) => inventory[field]).length >= 4;
        const notice = isComplete || isRover ? '' : '<p class="inventory-notice"><strong>Thông tin chưa đầy đủ.</strong> Agent này có thể đang dùng phiên bản cũ. Hãy cập nhật và khởi động lại <code>agent_connect</code>; heartbeat tiếp theo sẽ bổ sung dữ liệu.</p>';
        const details = isRover ? roverIdentityRows(inventory) : `<dl class="detail-list">${inventoryRows(inventory)}</dl>`;
        $('#inventoryContent').innerHTML = `${notice}${details}${roverSections}<p class="feature-meta">Cập nhật ${escapeHtml(response.updated_at || 'chưa có dữ liệu')}</p>`;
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
