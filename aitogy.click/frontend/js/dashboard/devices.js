import { $, deviceOnline, escapeHtml, relativeTime, state } from './state.js';

function clientVersion(device) {
    return device.agent_version || device.client_version || device.version || '—';
}

function platformLabel(device) {
    const value = String(device.platform || 'linux');
    return value.slice(0, 2).toUpperCase();
}

function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes <= 0) return '';
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    let amount = bytes;
    let unit = 0;
    while (amount >= 1024 && unit < units.length - 1) {
        amount /= 1024;
        unit += 1;
    }
    return `${amount >= 10 || unit === 0 ? Math.round(amount) : amount.toFixed(1)} ${units[unit]}`;
}

function hardwareLabel(device) {
    const inventory = device.inventory || {};
    const model = inventory.model || device.platform || 'Linux';
    const ram = formatBytes(inventory.ram_total_bytes);
    const cpu = inventory.cpu_model || '';
    return [model, cpu && cpu !== model ? cpu : '', ram && `${ram} RAM`].filter(Boolean).join(' · ');
}

function versionMarkup(device) {
    const version = clientVersion(device);
    if (device.is_synced !== false) {
        return `<div class="device-version-info"><span class="device-version">${escapeHtml(version)}</span></div>`;
    }
    const expected = device.expected_agent_version || 'server';
    const detail = (device.sync_errors || [])[0] || `Lệch phiên bản agent: mới nhất ${expected} · hiện tại ${version}`;
    return `<div class="device-version-info"><span class="device-version is-mismatch">${escapeHtml(version)}</span><span class="version-warning" title="${escapeHtml(detail)}"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>Lệch phiên bản agent: mới nhất ${escapeHtml(expected)} · hiện tại ${escapeHtml(version)}</span></div>`;
}

function healthNumber(value) {
    if (value === null || value === undefined || value === '') return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
}

function healthLevel(value, warning, danger) {
    if (value === null) return 'unknown';
    if (value >= danger) return 'danger';
    if (value >= warning) return 'warning';
    return 'ok';
}

function miniHealthMetric(label, value, unit, warning, danger) {
    const level = healthLevel(value, warning, danger);
    const display = value === null ? '—' : `${Math.round(value)}${unit}`;
    return `<span class="health-mini is-${level}"><span>${escapeHtml(label)}</span><strong>${escapeHtml(display)}</strong></span>`;
}

function healthMarkup(device) {
    const info = device.inventory?.system_info || {};
    const cpu = healthNumber(info.cpu?.usage_percent);
    const memory = healthNumber(info.memory?.percent);
    const disk = healthNumber(info.disk?.percent);
    const temperature = healthNumber(info.temperature?.celsius);
    const heapFree = healthNumber(info.memory?.free_heap_bytes);
    const heapTotal = healthNumber(info.memory?.total_heap_bytes);
    const roverMemory = heapFree !== null && heapTotal > 0 ? (heapTotal - heapFree) / heapTotal * 100 : null;
    const displayMemory = memory ?? roverMemory;
    const hasTelemetry = [cpu, displayMemory, disk, temperature].some((value) => value !== null);
    if (!hasTelemetry) {
        const rover = info.ntrip ? ` · NTRIP ${escapeHtml(info.ntrip.connected ? 'đã kết nối' : info.ntrip.state || 'đang chờ')}` : '';
        return `<button class="health-summary-button is-empty" type="button" data-action="health" data-device-id="${escapeHtml(device.id)}"><span>ESP ${escapeHtml(info.uptime_seconds === undefined ? 'đang chờ telemetry' : `uptime ${Math.floor(info.uptime_seconds)}s`)}</span><small>${escapeHtml(relativeTime(device.inventory_updated_at || device.last_seen_at))}${rover}</small></button>`;
    }
    const age = relativeTime(device.inventory_updated_at || device.last_seen_at);
    const onlineClass = deviceOnline(device) ? ' is-live' : ' is-stale';
    return `<button class="health-summary-button${onlineClass}" type="button" data-action="health" data-device-id="${escapeHtml(device.id)}" aria-label="Xem sức khỏe ${escapeHtml(device.name || device.id)}">
        <span class="health-mini-grid">
            ${miniHealthMetric('CPU', cpu, '%', 80, 95)}
            ${miniHealthMetric(info.ntrip ? 'Heap' : 'RAM', displayMemory, '%', 80, 95)}
            ${miniHealthMetric('Disk', disk, '%', 85, 95)}
            ${miniHealthMetric('Nhiệt', temperature, '°', 70, 80)}
        </span>
        <small>${escapeHtml(age)}${info.ntrip ? ` · NTRIP ${escapeHtml(info.ntrip.connected ? 'đã kết nối' : info.ntrip.state || 'chờ')}` : ''} · Xem sức khỏe</small>
    </button>`;
}

function emptyRow(title, detail, isError = false) {
    return `<tr><td class="table-message${isError ? ' is-error' : ''}" colspan="6"><strong>${escapeHtml(title)}</strong><br><span>${escapeHtml(detail)}</span></td></tr>`;
}

function deviceRow(device) {
    const online = deviceOnline(device);
    const provisioned = Boolean(device.provisioned);
    const name = device.name || device.hostname || device.id;
    const devType = device.device_type || 'fixed_base';
    const devTypeLabel = devType === 'rover_monitoring' ? 'Rover' : devType === 'mobile_4g' ? 'Base 4G' : 'Base cố định';
    const offlineText = provisioned ? relativeTime(device.last_seen_at) : 'Cần thiết lập';
    const seenText = online ? 'Đang online' : offlineText;
    const tags = Object.entries(device.tags || {}).map(([key, value]) => `${key}=${value}`);
    if (device.capabilities?.screen_sharing) tags.push('chia sẻ màn hình');
    if (!provisioned) tags.push('chưa thiết lập');
    const provisionReady = Boolean(device.mqtt_connected || device.websocket_connected);
    const shellDisabled = online ? '' : ' disabled';
    const provisionClass = provisionReady ? '' : ' is-disconnected';
    const provisionTitle = provisionReady ? '' : ' title="Agent chưa kết nối kênh điều khiển"';
    const action = provisioned
        ? `<div class="device-actions"><button class="connect-button" type="button" data-action="shell" data-device-id="${escapeHtml(device.id)}"${shellDisabled}>Mở shell <i class="bi bi-arrow-up-right" aria-hidden="true"></i></button><button class="table-action" type="button" data-action="inventory" data-device-id="${escapeHtml(device.id)}">Chi tiết</button><button class="table-action" type="button" data-action="tags" data-device-id="${escapeHtml(device.id)}">Nhãn</button><button class="table-action" type="button" data-action="manage" data-device-id="${escapeHtml(device.id)}">Quản lý</button>${devType === 'rover_monitoring' ? `<button class="table-action is-danger" type="button" data-action="reset-rover" data-device-id="${escapeHtml(device.id)}">Reset sạch</button>` : ''}</div>`
        : `<button class="connect-button provision-button${provisionClass}" type="button" data-action="provision" data-device-id="${escapeHtml(device.id)}"${provisionTitle}>Thiết lập agent <i class="bi bi-arrow-right" aria-hidden="true"></i></button>`;
    return `<tr>
        <td data-label="Thiết bị">
            <div class="device-identity">
                <span class="device-icon" aria-hidden="true">${escapeHtml(platformLabel(device))}</span>
                <div>
                    <div class="device-name-row">
                        <span class="device-name" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
                        <span class="device-type-pill is-${escapeHtml(devType)}">${escapeHtml(devTypeLabel)}</span>
                    </div>
                    <div class="device-id">${escapeHtml(device.id)}</div>
                </div>
             </div>
             <div class="device-tags">${tags.map((tag) => `<span class="device-tag">${escapeHtml(tag)}</span>`).join('')}</div>
         </td>
         <td data-label="Phiên bản agent">${versionMarkup(device)}</td>
         <td data-label="Phần cứng"><span class="hardware-summary">${escapeHtml(hardwareLabel(device))}</span></td>
         <td data-label="Sức khỏe">${healthMarkup(device)}</td>
         <td data-label="Lần cuối hoạt động"><span class="device-last-seen${online ? ' is-online' : ''}"><i class="status-dot${online ? ' online' : ''}" aria-hidden="true"></i>${escapeHtml(seenText)}</span></td>
        <td class="action-column" data-label="Thao tác">${action}</td>
    </tr>`;
}

function renderPagination(totalPages) {
    const pagination = $('#pagination');
    if (!pagination) return;
    if (totalPages <= 1) {
        pagination.innerHTML = '';
        return;
    }
    const previous = `<button class="page-button" type="button" data-page="${state.page - 1}" aria-label="Trang trước"${state.page === 1 ? ' disabled' : ''}><i class="bi bi-chevron-left" aria-hidden="true"></i></button>`;
    const next = `<button class="page-button" type="button" data-page="${state.page + 1}" aria-label="Trang sau"${state.page === totalPages ? ' disabled' : ''}><i class="bi bi-chevron-right" aria-hidden="true"></i></button>`;
    const pages = Array.from({length: totalPages}, (_, index) => index + 1).map((page) => `<button class="page-button${page === state.page ? ' is-active' : ''}" type="button" data-page="${page}" aria-label="Trang ${page}"${page === state.page ? ' aria-current="page"' : ''}>${page}</button>`).join('');
    pagination.innerHTML = previous + pages + next;
}

export function renderOverview() {
    const onlineDevices = state.devices.filter(deviceOnline);
    const onlineCount = onlineDevices.length;

    const sampleCount = $('#ovFleetSampleCount');
    if (sampleCount) sampleCount.textContent = `${onlineCount} thiết bị online`;

    // Calculate Fleet average resource telemetry
    const cpuVals = onlineDevices.map((d) => healthNumber(d.inventory?.system_info?.cpu?.usage_percent)).filter((v) => v !== null);
    const ramVals = onlineDevices.map((d) => healthNumber(d.inventory?.system_info?.memory?.percent)).filter((v) => v !== null);
    const tempVals = onlineDevices.map((d) => healthNumber(d.inventory?.system_info?.temperature?.celsius)).filter((v) => v !== null);
    const diskVals = onlineDevices.map((d) => healthNumber(d.inventory?.system_info?.disk?.percent)).filter((v) => v !== null);

    const avg = (arr) => arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null;
    const avgCpu = avg(cpuVals);
    const avgRam = avg(ramVals);
    const avgTemp = avg(tempVals);
    const avgDisk = avg(diskVals);

    const updateMeter = (idVal, idBar, val, unit) => {
        const textEl = $(`#${idVal}`);
        const barEl = $(`#${idBar}`);
        if (textEl) textEl.textContent = val !== null ? `${Math.round(val)}${unit}` : `—${unit}`;
        if (barEl) barEl.style.width = val !== null ? `${Math.max(0, Math.min(100, Math.round(val)))}%` : '0%';
    };

    updateMeter('ovAvgCpu', 'ovAvgCpuBar', avgCpu, '%');
    updateMeter('ovAvgRam', 'ovAvgRamBar', avgRam, '%');
    updateMeter('ovAvgTemp', 'ovAvgTempBar', avgTemp, '°C');
    updateMeter('ovAvgDisk', 'ovAvgDiskBar', avgDisk, '%');

    // Render Recent Active Devices Preview
    const recentList = $('#overviewRecentList');
    if (recentList) {
        if (!state.devices.length) {
            recentList.innerHTML = '<tr><td class="table-message" colspan="5">Chưa có thiết bị nào trong fleet. Hãy kích hoạt agent mới.</td></tr>';
        } else {
            const sorted = [...state.devices].sort((a, b) => {
                const ta = a.last_seen_at ? new Date(a.last_seen_at).getTime() : 0;
                const tb = b.last_seen_at ? new Date(b.last_seen_at).getTime() : 0;
                return tb - ta;
            }).slice(0, 5);

            recentList.innerHTML = sorted.map((device) => {
                const online = deviceOnline(device);
                const name = device.name || device.hostname || device.id;
                const hardware = hardwareLabel(device);
                const devType = device.device_type || 'fixed_base';
                const devTypeLabel = devType === 'rover_monitoring' ? 'Rover' : devType === 'mobile_4g' ? 'Base 4G' : 'Base cố định';
                const offlineText = device.provisioned ? relativeTime(device.last_seen_at) : 'Cần thiết lập';
                const seenText = online ? 'Đang online' : offlineText;
                const shellDisabled = online ? '' : ' disabled';
                const action = device.provisioned
                    ? `<button class="connect-button" type="button" data-action="shell" data-device-id="${escapeHtml(device.id)}"${shellDisabled}>Mở shell <i class="bi bi-arrow-up-right" aria-hidden="true"></i></button>`
                    : `<button class="connect-button provision-button" type="button" data-action="provision" data-device-id="${escapeHtml(device.id)}">Thiết lập agent <i class="bi bi-arrow-right" aria-hidden="true"></i></button>`;
                return `<tr>
                    <td>
                        <div class="device-identity">
                            <span class="device-icon" aria-hidden="true">${escapeHtml(platformLabel(device))}</span>
                            <div>
                                <div class="device-name-row">
                                    <span class="device-name" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
                                    <span class="device-type-pill is-${escapeHtml(devType)}">${escapeHtml(devTypeLabel)}</span>
                                </div>
                                <div class="device-id">${escapeHtml(device.id)}</div>
                            </div>
                        </div>
                    </td>
                    <td><span class="hardware-summary">${escapeHtml(hardware)}</span></td>
                    <td><span class="device-last-seen${online ? ' is-online' : ''}"><i class="status-dot${online ? ' online' : ''}" aria-hidden="true"></i>${escapeHtml(seenText)}</span></td>
                    <td>${escapeHtml(relativeTime(device.last_seen_at))}</td>
                    <td class="action-column">${action}</td>
                </tr>`;
            }).join('');
        }
    }
}

export function renderDevices() {
    const list = $('#deviceList');
    const total = state.devices.length;
    const totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    state.page = Math.min(state.page, totalPages);
    const start = (state.page - 1) * state.pageSize;
    const visible = state.devices.slice(start, start + state.pageSize);
    if (list) {
        if (!visible.length) {
            list.innerHTML = emptyRow('Chưa có agent nào được đăng ký', 'Cài đặt Aitogy Linux agent trên thiết bị để hiển thị tại đây.');
        } else {
            list.innerHTML = visible.map(deviceRow).join('');
        }
    }
    const end = Math.min(start + visible.length, total);
    const pageSummary = $('#pageSummary');
    if (pageSummary) pageSummary.textContent = total ? `Hiển thị ${start + 1}–${end} trên ${total}` : 'Chưa có thiết bị';
    const mismatched = state.devices.filter((device) => device.is_synced === false).length;
    const metricTotal = $('#metricTotal');
    const metricOnline = $('#metricOnline');
    const metricMismatch = $('#metricMismatch');
    if (metricTotal) metricTotal.textContent = total;
    if (metricOnline) metricOnline.textContent = state.devices.filter(deviceOnline).length;
    if (metricMismatch) metricMismatch.textContent = mismatched;
    document.querySelector('.metric-card-version')?.classList.toggle('is-warning', mismatched > 0);
    renderPagination(totalPages);
    renderOverview();
}

export function showDeviceError(error) {
    const list = $('#deviceList');
    if (list) list.innerHTML = emptyRow('Không tải được danh sách thiết bị', error.message, true);
    const pageSummary = $('#pageSummary');
    if (pageSummary) pageSummary.textContent = 'Không thể tải danh sách thiết bị';
}

export function bindDeviceActions(onShell, onProvision, onInventory, onHealth, onTags, onManage) {
    document.addEventListener('click', (event) => {
        const action = event.target.closest('[data-action="shell"]');
        if (action && !action.disabled) onShell(action.dataset.deviceId);

        const provision = event.target.closest('[data-action="provision"]');
        if (provision && !provision.disabled) onProvision(provision.dataset.deviceId);

        const inventory = event.target.closest('[data-action="inventory"]');
        if (inventory && onInventory) onInventory(inventory.dataset.deviceId);

        const health = event.target.closest('[data-action="health"]');
        if (health && onHealth) onHealth(health.dataset.deviceId);

        const tags = event.target.closest('[data-action="tags"]');
        if (tags && onTags) onTags(tags.dataset.deviceId);

        const manage = event.target.closest('[data-action="manage"]');
        if (manage && onManage) onManage(manage.dataset.deviceId);

        const pageButton = event.target.closest('[data-page]');
        if (pageButton && !pageButton.disabled) {
            state.page = Number(pageButton.dataset.page) || 1;
            renderDevices();
        }
    });
}
