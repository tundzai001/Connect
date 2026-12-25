export function finiteNumber(value) {
    if (value === null || value === undefined || value === '') return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
}

export function formatBytes(value) {
    const bytes = finiteNumber(value);
    if (bytes === null || bytes < 0) return '—';
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    let amount = bytes;
    let unit = 0;
    while (amount >= 1024 && unit < units.length - 1) {
        amount /= 1024;
        unit += 1;
    }
    return `${amount >= 10 || unit === 0 ? Math.round(amount) : amount.toFixed(1)} ${units[unit]}`;
}

export function formatUptime(seconds) {
    const value = finiteNumber(seconds);
    if (value === null || value < 0) return '—';
    if (value < 60) return `${Math.floor(value)} giây`;
    const days = Math.floor(value / 86400);
    const hours = Math.floor((value % 86400) / 3600);
    const minutes = Math.floor((value % 3600) / 60);
    return [days && `${days} ngày`, hours && `${hours} giờ`, !days && `${minutes} phút`].filter(Boolean).join(' ');
}

export function networkTypeLabel(info) {
    const raw = info?.cellular?.transport;
    return typeof raw === 'string' && raw ? raw : '';
}

export function protocolLabel(device) {
    const transport = device?.transport;
    if (!transport || transport === 'none') return '';
    return transport === 'websocket' ? 'WebSocket' : String(transport).toUpperCase();
}

export function sensorAlertText(info) {
    const status = info?.sensor_status;
    if (!status || status.connected !== false) return '';
    return status.error || status.status || 'Chưa tìm thấy';
}

const SERVICE_DISPLAY_NAMES = {
    'geodetic-agent.service': 'Dịch vụ Base',
    'water_sensor.service': 'Mực nước ngầm',
};

const SERVICE_STATE_LABELS = {
    active: 'Đang chạy',
    inactive: 'Mất kết nối',
    failed: 'Mất kết nối',
    activating: 'Đang khởi động',
    deactivating: 'Đang dừng',
    'not-found': 'Mất kết nối',
};

function serviceForDevice(name, device) {
    const type = device?.device_type;
    if (name === 'geodetic-agent.service') return !type || type === 'fixed_base' || type === 'mobile_4g';
    if (name === 'water_sensor.service') return type === 'water_level' || type === 'environment_monitoring';
    return true;
}

export function serviceFacts(info, device = null) {
    const services = info?.services;
    if (!services || typeof services !== 'object') return [];
    return Object.entries(services)
        .filter(([name, meta]) => meta && typeof meta === 'object' && (!device || serviceForDevice(name, device)))
        .map(([name, meta]) => {
            const label = SERVICE_DISPLAY_NAMES[name] || name.replace(/\.service$/, '');
            const state = String(meta.state || (meta.active ? 'active' : 'unknown'));
            const isAutoRestart = !meta.active && meta.sub_state === 'auto-restart';
            const stateText = isAutoRestart ? 'Lỗi' : (SERVICE_STATE_LABELS[state] || state);
            const detail = meta.active
                ? (meta.sub_state && meta.sub_state !== 'unknown' ? ` (${meta.sub_state})` : '')
                : isAutoRestart
                    ? ' (auto-restart)'
                    : (state !== 'inactive' && state !== 'not-found' ? ` (${state})` : '');
            return [label, `${stateText}${detail}`, !meta.active, name];
        });
}

export function isEsp(device, info = device?.inventory?.system_info) {
    return device?.device_type === 'rover_monitoring' || device?.capabilities?.rover_monitoring === true
        || /^esp(?:32|8266|-idf|ressif)/i.test(device?.platform || '')
        || /^esp(?:32|8266)/i.test(device?.inventory?.model || '')
        || info?.memory?.free_heap_bytes != null || (Boolean(info?.ntrip) && !device?.platform);
}

const SENSOR_METRIC_LABELS = {
    level_m: ['Mực nước', 'm', 3],
    pressure_kpa: ['Áp suất', 'kPa', 2],
    rainfall_mm: ['Lượng mưa', 'mm', 2],
    intensity_mm_h: ['Cường độ mưa', 'mm/h', 2],
    temp_c: ['Nhiệt độ', '°C', 1],
    humidity_pct: ['Độ ẩm', '%', 1],
    value: ['Giá trị', '', 3],
};

const SENSOR_STRING_LABELS = {
    status: 'Trạng thái',
    error: 'Lỗi',
};

export function sensorFacts(info) {
    const sensors = info?.sensors;
    if (!sensors || typeof sensors !== 'object') return [];
    const facts = [];
    for (const metrics of Object.values(sensors)) {
        if (!metrics || typeof metrics !== 'object') continue;
        for (const [key, raw] of Object.entries(metrics)) {
            const meta = SENSOR_METRIC_LABELS[key];
            const num = finiteNumber(raw);
            if (meta && num !== null) {
                const [label, unit, digits] = meta;
                facts.push([label, `${num.toFixed(digits)}${unit ? ` ${unit}` : ''}`]);
            } else if (num !== null) {
                facts.push([key, String(num)]);
            } else if (typeof raw === 'string' && raw) {
                facts.push([SENSOR_STRING_LABELS[key] || key, raw]);
            }
        }
    }
    if (info?.cellular?.transport) facts.push(['Đường truyền', info.cellular.transport]);
    if (finiteNumber(info?.uptime_seconds) !== null) facts.push(['Hoạt động', formatUptime(info.uptime_seconds)]);
    return facts;
}

// Use only measurements in the ESP status packet, including real zero values.
export function espFacts(info) {
    const {ntrip, memory, cellular} = info;
    const status = ntrip?.state || (ntrip?.configured === false ? 'Chưa cấu hình'
        : ntrip?.connected === true ? 'Đã kết nối' : ntrip?.connected === false ? 'Chưa kết nối' : '');
    const signal = finiteNumber(info.rssi_dbm);
    // The modem reports signal quality, whereas Wi-Fi reports RSSI in dBm.
    const strength = signal < 0 ? `${signal} dBm`
        : cellular?.transport === '4G' && signal !== null && signal <= 31 ? `${signal}/31` : '';
    return [
        ['Mực nước', finiteNumber(info.level_m) !== null ? `${Number(info.level_m).toFixed(3)} m` : ''],
        ['Áp suất', finiteNumber(info.pressure_kpa) !== null ? `${Number(info.pressure_kpa).toFixed(2)} kPa` : ''],
        ['NTRIP', status],
        ['RTCM đã nhận', formatBytes(ntrip?.correction_bytes)],
        ['Heap trống', formatBytes(memory?.free_heap_bytes)],
        ['Hoạt động', formatUptime(info.uptime_seconds)],
        ['Đường truyền', cellular?.transport],
        ['Tín hiệu', strength],
        ['Tổng heap', formatBytes(memory?.total_heap_bytes)],
        ['Firmware', formatBytes(info.disk?.firmware_bytes)],
    ].filter(([, value]) => value && value !== '—');
}
