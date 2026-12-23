import { espFacts, finiteNumber, formatBytes, formatUptime, isEsp, networkTypeLabel, protocolLabel, sensorAlertText, sensorFacts, serviceFacts } from './health.js';
import { $, deviceOnline, escapeHtml, relativeTime, state } from './state.js';

function clientVersion(device) {
    return device.agent_version || device.client_version || device.version || '—';
}

function platformLabel(device) {
    const value = String(device.platform || 'linux');
    return value.slice(0, 2).toUpperCase();
}

function hardwareLabel(device) {
    const inventory = device.inventory || {};
    if (isEsp(device)) return inventory.model || device.platform || 'ESP32';
    const model = inventory.model || device.platform || 'Linux';
    const ram = inventory.ram_total_bytes > 0 ? formatBytes(inventory.ram_total_bytes) : null;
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
    const sensors = sensorFacts(info);
    const cpu = finiteNumber(info.cpu?.usage_percent);
    const memory = finiteNumber(info.memory?.percent);
    const disk = finiteNumber(info.disk?.percent);
    const temperature = finiteNumber(info.temperature?.celsius);
    const hasTelemetry = [cpu, memory, disk, temperature].some((value) => value !== null);
    if (isEsp(device) || (sensors.length && !hasTelemetry)) {
        const facts = (sensors.length ? sensors : espFacts(info)).slice(0, 3);
        const metrics = facts.map(([label, value]) => `<span class="health-mini"><span>${label}</span><strong>${escapeHtml(value)}</strong></span>`).join('');
        const age = relativeTime(device.inventory_updated_at || device.last_seen_at);
        const note = deviceOnline(device) ? 'Cập nhật' : 'Dữ liệu lần cuối';
        return `<button class="health-summary-button esp-health${metrics ? '' : ' is-empty'}" type="button" data-action="health" data-device-id="${escapeHtml(device.id)}">
            ${metrics ? `<span class="health-mini-grid">${metrics}</span><small>${note} · ${escapeHtml(age)}</small>` : '<span>Đang chờ dữ liệu</span>'}
        </button>`;
    }
    if (!hasTelemetry) {
        return `<button class="health-summary-button is-empty" type="button" data-action="health" data-device-id="${escapeHtml(device.id)}"><span>${escapeHtml(info.uptime_seconds === undefined ? 'Đang chờ dữ liệu' : `Hoạt động ${Math.floor(info.uptime_seconds)} giây`)}</span><small>${escapeHtml(relativeTime(device.inventory_updated_at || device.last_seen_at))}</small></button>`;
    }
    const age = relativeTime(device.inventory_updated_at || device.last_seen_at);
    const onlineClass = deviceOnline(device) ? ' is-live' : ' is-stale';
    const network = networkTypeLabel(info);
    const protocol = protocolLabel(device);
    const uptimeVal = finiteNumber(info.uptime_seconds);
    const extraFacts = [
        ...(network ? [['Mạng', network]] : []),
        ...(protocol ? [['Giao thức', protocol]] : []),
        ...(uptimeVal !== null ? [['Uptime', formatUptime(uptimeVal)]] : []),
    ];
    const sensorAlert = sensorAlertText(info);
    const serviceBadges = serviceFacts(info, device)
        .map(([label, text, isDown]) => [label, isDown ? text : 'Hoạt động', isDown ? ' is-danger' : ' is-ok']);
    const hideStaleSensors = Boolean(sensorAlert) || serviceBadges.some(([, , tone]) => tone === ' is-danger');
    const sensorList = sensorAlert
        ? [['RS485', sensorAlert, ' is-danger']]
        : hideStaleSensors
        ? []
        : sensors.filter(([label]) => !['Đường truyền', 'Hoạt động'].includes(label)).slice(0, 2).map(([l, v]) => [l, v, '']);
    const sensorMetrics = [
        ...serviceBadges,
        ...sensorList,
        ...extraFacts.map(([l, v]) => [l, v, '']),
    ]
        .map(([label, value, tone]) => `<span class="health-mini${tone}"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></span>`)
        .join('');
    const sensorBlock = sensorMetrics
        ? `<span class="health-mini-grid is-meta" style="margin-bottom:6px;padding-bottom:6px;border-bottom:1px solid rgba(255,255,255,.08)">${sensorMetrics}</span>`
        : '';
    return `<button class="health-summary-button${onlineClass}" type="button" data-action="health" data-device-id="${escapeHtml(device.id)}" aria-label="Xem sức khỏe ${escapeHtml(device.name || device.id)}">
        ${sensorBlock}
        <span class="health-mini-grid">
            ${miniHealthMetric('CPU', cpu, '%', 80, 95)}
            ${miniHealthMetric('RAM', memory, '%', 80, 95)}
            ${miniHealthMetric('Disk', disk, '%', 85, 95)}
            ${miniHealthMetric('Nhiệt', temperature, '°', 70, 80)}
        </span>
        <small>${escapeHtml(age)} · Xem sức khỏe</small>
    </button>`;
}

function emptyRow(error) {
    const filtered = state.query || state.statusFilter || state.networkId || state.groupId;
    const rover = new URLSearchParams(location.search).get('type') === 'rover_monitoring';
    let title = rover ? 'Chưa có Rover' : 'Chưa có trạm Base cố định';
    let detail = rover ? 'Kết nối chip Rover rồi chọn “Tạo Rover” để bắt đầu.' : 'Trạm sẽ xuất hiện tại đây khi kết nối với hệ thống.';
    let action = '';
    if (error) {
        title = 'Không tải được danh sách thiết bị';
        detail = error.message;
        action = '<button type="button" class="refresh-button" id="retryDevices">Thử lại</button>';
    } else if (filtered) {
        title = 'Không tìm thấy thiết bị phù hợp';
        detail = 'Thử từ khóa khác hoặc xóa bộ lọc để xem tất cả thiết bị trong nhóm.';
        action = '<button type="button" class="refresh-button" id="clearDeviceFilters">Xóa bộ lọc</button>';
    }
    const illustration = error || filtered
        ? `<i class="bi bi-${error ? 'cloud-slash' : 'search'}" aria-hidden="true"></i>`
        : '<img src="/assets/gnss-station.svg" alt="" width="240" height="126">';
    return `<tr><td class="table-message${error ? ' is-error' : ''}" colspan="6">
        <div class="device-empty" role="${error ? 'alert' : 'status'}">
            ${illustration}<strong>${escapeHtml(title)}</strong><span>${escapeHtml(detail)}</span>${action}
        </div>
    </td></tr>`;
}

function supportsShell(device) {
    return device.capabilities?.shell ?? !isEsp(device);
}

const renderedDeviceRows = new WeakMap();
const renderedMonitoringViews = new WeakMap();

function monitoringActions(device, {admin, canCreate}, tool) {
    const rover = device.device_type === 'rover_monitoring';
    const water = device.device_type === 'water_level';
    const ota = rover ? device.provisioned : water && device.capabilities?.water_ota === true;
    const systemAdmin = ['admin', 'owner'].includes(state.user?.role);
    const connected = device.mqtt_connected || device.websocket_connected;
    const id = escapeHtml(device.id);
    const shell = device.provisioned && supportsShell(device);
    const primary = shell
        ? `<button class="connect-button" type="button" data-action="shell" data-device-id="${id}"${connected ? '' : ' disabled'}><i class="bi bi-terminal" aria-hidden="true"></i>Mở SSH</button>`
        : `<button class="connect-button" type="button" data-action="inventory" data-device-id="${id}"><i class="bi bi-info-circle" aria-hidden="true"></i>Chi tiết</button>`;
    return `<div class="device-actions">
        ${primary}
        ${shell ? tool('inventory', 'info-circle', 'Chi tiết') : ''}
        ${!isEsp(device) && systemAdmin ? tool('tags', 'tags', 'Nhãn') : ''}
        ${admin && rover && device.provisioned ? tool('manage', 'sliders', 'Cấu hình') : ''}
        ${canCreate && rover && !device.provisioned ? tool('setup-rover', 'gear', 'Thiết lập Rover', !connected) : ''}
        ${admin && (!rover || (!canCreate && !device.provisioned)) ? tool('manage', 'folder2', 'Phân dự án') : ''}
        ${admin && (device.device_type === 'environment_monitoring' || water) ? tool('sensor-config', 'broadcast', 'Cấu hình MQTT phụ') : ''}
        ${admin && ota && device.mqtt_connected ? tool('monitor-ota', 'cloud-arrow-up', 'Cập nhật OTA') : ''}
        ${water && !ota && systemAdmin ? tool('water-ota-key', 'key', 'Sao chép khóa OTA') : ''}
    </div>${(rover || water) && (!ota || !device.mqtt_connected)
        ? `<small class="monitoring-ota-status">${ota ? 'OTA cần MQTT' : 'OTA chưa sẵn sàng'}</small>`
        : ''}`;
}

function deviceRow(device, enterIndex = null, monitoring = null) {
    const online = deviceOnline(device);
    const provisioned = Boolean(device.provisioned);
    const name = device.name || device.hostname || device.id;
    const rover = device.device_type === 'rover_monitoring';
    const water = device.device_type === 'water_level';
    const id = escapeHtml(device.id);
    const seenText = online ? 'Trực tuyến' : 'Ngoại tuyến';
    const tags = Object.entries(device.tags || {}).map(([key, value]) => `${key}=${value}`);
    if (monitoring) tags.unshift(rover ? 'Rover GNSS' : water ? 'Water Level' : 'Quan trắc môi trường');
    if (device.capabilities?.screen_sharing) tags.push('chia sẻ màn hình');
    if (!provisioned) tags.push('chưa thiết lập');
    const provisionReady = Boolean(device.mqtt_connected || device.websocket_connected);
    const shellDisabled = online ? '' : ' disabled';
    const provisionClass = provisionReady ? '' : ' is-disconnected';
    const provisionTitle = provisionReady ? '' : ' title="Thiết bị chưa kết nối kênh điều khiển"';
    const tool = (action, icon, label, disabled = false) => `
        <button class="table-action${action === 'reset-rover' || action === 'delete-device' ? ' is-danger' : ''}" type="button" data-action="${action}" data-device-id="${id}" title="${label}" aria-label="${label}"${disabled ? ' disabled' : ''}>
            <i class="bi bi-${icon}" aria-hidden="true"></i><span>${label}</span>
        </button>`;
    const action = monitoring ? monitoringActions(device, monitoring, tool)
        : provisioned
        ? `<div class="device-actions">
            ${supportsShell(device) ? `<button class="connect-button" type="button" data-action="shell" data-device-id="${id}"${shellDisabled}><i class="bi bi-terminal" aria-hidden="true"></i>Mở shell</button>
                ${tool('inventory', 'info-circle', 'Chi tiết')}`
                : `<button class="connect-button" type="button" data-action="inventory" data-device-id="${id}"><i class="bi bi-info-circle" aria-hidden="true"></i>Chi tiết</button>`}
            ${tool('tags', 'tags', 'Nhãn')}
            ${tool('manage', 'sliders', 'Quản lý')}
            ${device.device_type === 'fixed_base' ? tool('restart-base', 'arrow-repeat', 'Restart Base', !online) : ''}
            ${rover ? tool('reset-rover', 'arrow-counterclockwise', 'Đặt lại Rover') : ''}
        </div>`
        : `<div class="device-actions">
            <button class="connect-button provision-button${provisionClass}" type="button" data-action="${rover ? 'setup-rover' : 'provision'}" data-device-id="${id}"${provisionTitle}${rover && !provisionReady ? ' disabled' : ''}>Thiết lập ${rover ? 'Rover' : 'Base'} <i class="bi bi-arrow-right" aria-hidden="true"></i></button>
            ${tool('delete-device', 'trash', 'Xoá')}
        </div>`;
    const entrance = enterIndex === null ? '' : ` class="device-row-enter" style="--device-row-delay:${Math.min(enterIndex, 9) * 42}ms"`;
    return `<tr${entrance}>
        <td data-label="Thiết bị">
            <div class="device-identity">
                <span class="device-icon" aria-hidden="true"><i class="bi bi-${rover ? 'crosshair' : water ? 'droplet' : monitoring ? 'activity' : 'broadcast-pin'}"></i></span>
                <div>
                    <div class="device-name-row">
                        <span class="device-name" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
                    </div>
                    <div class="device-id">${escapeHtml(device.id)}</div>
                </div>
             </div>
             <div class="device-tags">${tags.map((tag) => `<span class="device-tag">${escapeHtml(tag)}</span>`).join('')}</div>
         </td>
         <td data-label="Phiên bản">${versionMarkup(device)}</td>
         <td data-label="Phần cứng"><span class="hardware-summary">${escapeHtml(hardwareLabel(device))}</span></td>
         <td class="health-cell" data-label="Sức khỏe">${healthMarkup(device)}</td>
         <td data-label="Trạng thái"><div><span class="device-last-seen${online ? ' is-online' : ''}"><i class="status-dot${online ? ' online' : ''}" aria-hidden="true"></i>${seenText}</span>
             ${online ? '' : `<small class="last-activity">${escapeHtml(relativeTime(device.last_seen_at))}</small>`}</div></td>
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
    const pending = state.devices.filter(device => !device.provisioned && !isEsp(device));
    const pendingList = $('#pendingPiList');
    if (pendingList) {
        const connected = pending.filter(device => device.mqtt_connected || device.websocket_connected).length;
        $('#pendingPiSummary').textContent = `${pending.length} thiết bị chờ thiết lập · ${connected} đang kết nối`;
        pendingList.innerHTML = pending.map(device => {
            const ready = device.mqtt_connected || device.websocket_connected;
            const id = escapeHtml(device.id);
            return `<div class="monitoring-project-actions" style="flex-wrap:nowrap">
                <button type="button" class="monitoring-project" style="flex:1" data-action="pair-pi"
                    data-device-id="${id}"${ready ? '' : ' disabled'}>
                    <i class="bi bi-pc-display" aria-hidden="true"></i><strong>${escapeHtml(device.name || device.id)}</strong>
                    <span>${id} · ${ready ? 'Chọn chức năng' : 'Chưa kết nối'}</span><i class="bi bi-arrow-right" aria-hidden="true"></i>
                </button>
                <button type="button" class="table-action is-danger" data-action="delete-device" data-device-id="${id}" title="Xoá thiết bị" aria-label="Xoá thiết bị ${id}">
                    <i class="bi bi-trash" aria-hidden="true"></i><span>Xoá</span>
                </button>
            </div>`;
        }).join('') || '<p>Chưa nhận được tín hiệu từ Pi / Linux mới. Kiểm tra kết nối MQTT của agent rồi làm mới Dashboard.</p>';
    }
    const onlineDevices = state.devices.filter(deviceOnline);
    const onlineCount = onlineDevices.length;

    const sampleCount = $('#ovFleetSampleCount');
    if (sampleCount) sampleCount.textContent = `${onlineCount} thiết bị online`;

    const linuxDevices = onlineDevices.filter((device) => !isEsp(device));
    const cpuVals = linuxDevices.map((d) => finiteNumber(d.inventory?.system_info?.cpu?.usage_percent)).filter((v) => v !== null);
    const ramVals = linuxDevices.map((d) => finiteNumber(d.inventory?.system_info?.memory?.percent)).filter((v) => v !== null);
    const tempVals = linuxDevices.map((d) => finiteNumber(d.inventory?.system_info?.temperature?.celsius)).filter((v) => v !== null);
    const diskVals = linuxDevices.map((d) => finiteNumber(d.inventory?.system_info?.disk?.percent)).filter((v) => v !== null);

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
        const recentDevices = state.devices.filter(device => device.provisioned || isEsp(device));
        if (!recentDevices.length) {
            recentList.innerHTML = '<tr><td class="table-message" colspan="5">Chưa có thiết bị nào trong fleet. Hãy kích hoạt agent mới.</td></tr>';
        } else {
            const sorted = recentDevices.sort((a, b) => {
                const ta = a.last_seen_at ? new Date(a.last_seen_at).getTime() : 0;
                const tb = b.last_seen_at ? new Date(b.last_seen_at).getTime() : 0;
                return tb - ta;
            }).slice(0, 5);

            recentList.innerHTML = sorted.map((device) => {
                const online = deviceOnline(device);
                const name = device.name || device.hostname || device.id;
                const hardware = hardwareLabel(device);
                const devType = device.device_type || 'fixed_base';
                const devTypeLabel = device.device_type_label || (devType === 'rover_monitoring' ? 'Rover' : devType === 'mobile_4g' ? 'Base 4G' : 'Base GNSS');
                const offlineText = device.provisioned ? relativeTime(device.last_seen_at) : 'Cần thiết lập';
                const seenText = online ? 'Trực tuyến' : offlineText;
                const shellDisabled = online ? '' : ' disabled';
                const action = !supportsShell(device)
                    ? `<button class="connect-button" type="button" data-action="inventory" data-device-id="${escapeHtml(device.id)}">Chi tiết</button>`
                    : device.provisioned
                    ? `<button class="connect-button" type="button" data-action="shell" data-device-id="${escapeHtml(device.id)}"${shellDisabled}>Mở shell <i class="bi bi-arrow-up-right" aria-hidden="true"></i></button>`
                    : `<button class="connect-button provision-button" type="button" data-action="pair-pi" data-device-id="${escapeHtml(device.id)}">Thiết lập agent <i class="bi bi-arrow-right" aria-hidden="true"></i></button>`;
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

function renderMonitoring(panel) {
    const projects = new Map(state.networks.map(project => [project.id, {...project, devices: []}]));
    for (const device of state.devices) {
        if (!device.provisioned && device.device_type === 'environment_monitoring') continue;
        const id = device.network_id || 'unassigned';
        if (!projects.has(id)) projects.set(id, {
            id, name: device.network_name || 'Chưa phân dự án', devices: [],
        });
        projects.get(id).devices.push(device);
    }
    const active = projects.get(state.monitorProject);
    const viewKey = active ? active.id : '';
    const previousView = renderedMonitoringViews.get(panel);
    const viewChanged = previousView !== viewKey;
    renderedMonitoringViews.set(panel, viewKey);
    const enterClass = previousView !== undefined && viewChanged
        ? (active ? ' monitoring-enter-forward' : ' monitoring-enter-back')
        : '';
    const admin = ['admin', 'owner'].includes(state.user?.role) || ['admin', 'owner'].includes(active?.role);
    const canCreate = active && active.id !== 'unassigned' && admin;
    const region = panel.closest('#monitoringPanel');
    const table = $('#monitoringDeviceTable');
    table.hidden = !active;
    const focused = document.activeElement;
    if (focused?.id === 'monitoringHeading') {
        queueMicrotask(() => $('#monitoringHeading')?.focus());
    } else if (region.contains(focused) && focused.matches('button')) {
        const {monitorProject, action, deviceId} = focused.dataset;
        queueMicrotask(() => [...region.querySelectorAll('button')].find(button =>
            button.dataset.monitorProject === monitorProject && button.dataset.action === action
            && button.dataset.deviceId === deviceId)?.focus());
    }
    if (!active) {
        panel.innerHTML = `<div class="monitoring-heading${enterClass}"><div><h2 id="monitoringHeading" tabindex="-1">Dự án</h2><p>${projects.size - Number(projects.has('unassigned'))} dự án · ${[...projects.values()].reduce((count, project) => count + project.devices.length, 0)} thiết bị</p></div></div>
            <div class="monitoring-grid${enterClass}">${[...projects.values()].map(project => {
                const online = project.devices.filter(deviceOnline).length;
                return `<button type="button" class="monitoring-project" data-monitor-project="${escapeHtml(project.id)}">
                    <i class="bi bi-folder2" aria-hidden="true"></i><strong>${escapeHtml(project.name)}</strong>
                    <span>${project.devices.length} thiết bị · ${online} đang kết nối</span><i class="bi bi-arrow-right" aria-hidden="true"></i>
                </button>`;
            }).join('') || '<p>Chưa có dự án. Tạo dự án trong mục Quản trị.</p>'}</div>`;
        return;
    }
    panel.innerHTML = `<div class="monitoring-heading${enterClass}"><div><button type="button" class="secondary-button" data-monitor-project=""><i class="bi bi-arrow-left" aria-hidden="true"></i> Dự án</button>
        <h2 id="monitoringHeading" tabindex="-1">${escapeHtml(active.name)}</h2></div>
        <div class="monitoring-project-actions"><span>${active.devices.length} thiết bị</span>
            ${canCreate ? '<button type="button" class="primary-button compact-button" data-action="create-rover"><i class="bi bi-plus" aria-hidden="true"></i> Tạo Rover</button>' : ''}
        </div></div>`;
    $('#monitoringDeviceList').innerHTML = active.devices.length
        ? active.devices.map((device, index) => deviceRow(device, viewChanged ? index : null, {admin, canCreate})).join('')
        : '<tr><td class="table-message" colspan="6"><div class="monitoring-empty" role="status">Chưa có thiết bị quan trắc trong dự án.</div></td></tr>';
}

export function renderDevices() {
    const monitoring = $('#monitoringContent');
    if (monitoring?.closest('#monitoringPanel')?.hidden === false && location.pathname === '/devices') {
        const totals = $('#deviceTotals');
        if (totals) totals.hidden = true;
        renderMonitoring(monitoring);
        return;
    }
    const list = $('#deviceList');
    const total = state.devices.length;
    const totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    state.page = Math.min(state.page, totalPages);
    const start = (state.page - 1) * state.pageSize;
    const visible = state.devices.slice(start, start + state.pageSize);
    if (list) {
        const signature = JSON.stringify([globalThis.location?.pathname, ...visible.map(({id}) => id)]);
        const animate = renderedDeviceRows.get(list) !== signature;
        renderedDeviceRows.set(list, signature);
        list.innerHTML = visible.length
            ? visible.map((device, index) => deviceRow(device, animate ? index : null)).join('')
            : emptyRow();
    }
    const end = Math.min(start + visible.length, total);
    const pageSummary = $('#pageSummary');
    if (pageSummary) pageSummary.textContent = total ? `Hiển thị ${start + 1}–${end} trên ${total}` : 'Chưa có thiết bị';
    const mismatched = state.devices.filter((device) => device.is_synced === false).length;
    const metricTotal = $('#metricTotal');
    const metricOnline = $('#metricOnline');
    const metricMismatch = $('#metricMismatch');
    if (metricTotal) metricTotal.textContent = total;
    const online = state.devices.filter(deviceOnline).length;
    if (metricOnline) metricOnline.textContent = online;
    const totals = $('#deviceTotals');
    if (totals) {
        totals.hidden = !total;
        $('#deviceCount').textContent = total;
        $('#onlineCount').textContent = online;
        $('#offlineCount').textContent = total - online;
    }
    if (metricMismatch) metricMismatch.textContent = mismatched;
    document.querySelector('.metric-card-version')?.classList.toggle('is-warning', mismatched > 0);
    renderPagination(totalPages);
    renderOverview();
}

export function showDeviceError(error) {
    const monitoring = $('#monitoringContent');
    if (monitoring?.closest('#monitoringPanel')?.hidden === false && location.pathname === '/devices') {
        $('#monitoringDeviceTable').hidden = true;
        const totals = $('#deviceTotals');
        if (totals) totals.hidden = true;
        monitoring.innerHTML = `<p role="alert">${escapeHtml(error.message)}</p><button class="secondary-button" type="button" data-monitor-retry>Thử lại</button>`;
        return;
    }
    const totals = $('#deviceTotals');
    if (totals) totals.hidden = true;
    const list = $('#deviceList');
    if (list) list.innerHTML = emptyRow(error);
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
