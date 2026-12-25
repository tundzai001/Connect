import assert from 'node:assert/strict';
import test from 'node:test';
import {state} from '../aitogy.click/frontend/js/dashboard/state.js';

function documentWith(ids) {
    const elements = new Map(ids.map(id => [id, {innerHTML: '', textContent: '', hidden: false, value: '', style: {}, classList: {toggle() {}}}]));
    globalThis.document = {querySelector: selector => elements.get(selector.slice(1)) || null};
    return id => elements.get(id);
}

test('device list escapes names and distinguishes connected, offline and unprovisioned agents', async () => {
    const get = documentWith(['deviceList', 'pageSummary', 'pagination', 'metricTotal', 'metricOnline', 'metricMismatch']);
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    state.page = 1;
    state.devices = [
        {id: 'active', name: '<script>', status: 'online', provisioned: true, is_synced: false, agent_version: '1', expected_agent_version: '2'},
        {id: 'offline', status: 'offline', provisioned: true},
        {id: 'new', status: 'offline', provisioned: false},
    ];
    renderDevices();
    const html = get('deviceList').innerHTML;
    assert.match(html, /&lt;script&gt;/);
    assert.doesNotMatch(html, /<script>/);
    assert.match(html, /Lệch phiên bản agent/);
    assert.match(html, /data-action="provision" data-device-id="new"/);
    assert.match(html, /data-action="shell" data-device-id="offline" disabled/);
    assert.equal(get('metricOnline').textContent, 1);
    assert.equal(get('metricMismatch').textContent, 1);
});

test('project workspace only offers editing actions to managers', async () => {
    const get = documentWith(['projectList', 'projectCount', 'projectListPanel', 'projectDetailPanel', 'userProjectSelect']);
    globalThis.location = {hash: '', pathname: '/management'};
    globalThis.window = {addEventListener() {}};
    const {renderAdminWorkspace} = await import('../aitogy.click/frontend/js/dashboard/admin.js');
    state.networks = [{id: 'a', name: '<Owner>', role: 'owner'}, {id: 'b', name: 'Read only', role: 'viewer'}];
    renderAdminWorkspace();
    const html = get('projectList').innerHTML;
    assert.match(html, /&lt;Owner&gt;/);
    assert.equal((html.match(/data-project-settings=/g) || []).length, 1);
    assert.equal(get('projectCount').textContent, '2 dự án');
    assert.equal(get('projectDetailPanel').hidden, true);
});

test('device list distinguishes an empty Rover fleet, filtered results and a failed refresh', async () => {
    const savedLocation = globalThis.location;
    const previous = {...state};
    const get = documentWith(['deviceList', 'deviceTotals', 'deviceCount', 'onlineCount', 'offlineCount']);
    const {renderDevices, showDeviceError} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    try {
        globalThis.location = {search: '?type=rover_monitoring'};
        Object.assign(state, {devices: [], query: '', statusFilter: '', networkId: '', groupId: ''});
        renderDevices();
        assert.match(get('deviceList').innerHTML, /Chưa có Rover/);
        assert.doesNotMatch(get('deviceList').innerHTML, /clearDeviceFilters|Linux agent/);
        state.networkId = 'project';
        renderDevices();
        assert.match(get('deviceList').innerHTML, /clearDeviceFilters/);
        state.devices = [
            {id: 'a', status: 'online', device_type: 'rover_monitoring', mqtt_connected: true},
            {id: 'b', status: 'offline', device_type: 'rover_monitoring'},
        ];
        renderDevices();
        assert.equal(get('deviceTotals').hidden, false);
        assert.equal(get('deviceCount').textContent, 2);
        assert.equal(get('onlineCount').textContent, 1);
        assert.equal(get('offlineCount').textContent, 1);
        assert.match(get('deviceList').innerHTML, /data-action="setup-rover" data-device-id="a">/);
        assert.match(get('deviceList').innerHTML, /data-action="setup-rover" data-device-id="b"[^>]* disabled>/);
        showDeviceError(new Error('<error>'));
        assert.equal(get('deviceTotals').hidden, true);
        assert.match(get('deviceList').innerHTML, /&lt;error&gt;.*retryDevices/);
    } finally {
        Object.assign(state, previous);
        globalThis.location = savedLocation;
    }
});

test('ESP health shows firmware measurements only and handles missing and zero values', async () => {
    const get = documentWith(['deviceList', 'healthTitle', 'healthContent']);
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    const {openHealth, stopHealthPoll} = await import('../aitogy.click/frontend/js/dashboard/features.js');
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    const previous = {...state};
    const original = backend.deviceHealth;
    const info = {
        memory: {free_heap_bytes: 81920, total_heap_bytes: 262144},
        ntrip: {connected: true, correction_bytes: 0},
        cellular: {transport: '4G'}, rssi_dbm: 24, uptime_seconds: 100,
        cpu: {usage_percent: 22}, temperature: {celsius: 38}, disk: {percent: 48},
    };
    try {
        state.devices = [{id: 'r1', device_type: 'rover_monitoring', status: 'online', provisioned: true, inventory: {system_info: info}}];
        backend.deviceHealth = async () => ({online: true, system_info: info});
        renderDevices();
        await openHealth('r1');
        for (const html of [get('deviceList').innerHTML, get('healthContent').innerHTML]) {
            assert.match(html, /Đã kết nối/);
            assert.match(html, /0 B/);
            assert.match(html, /80 KiB/);
            assert.doesNotMatch(html, /CPU|Nhiệt|Disk|Ổ cứng|Mở shell/);
        }
        assert.match(get('healthContent').innerHTML, /24\/31/);
        assert.match(get('healthContent').innerHTML, /1 phút/);
        backend.deviceHealth = async () => ({system_info: {}});
        await openHealth('r1');
        assert.match(get('healthContent').innerHTML, /Đang chờ dữ liệu/);
        assert.doesNotMatch(get('healthContent').innerHTML, /CPU|Nhiệt|0 B/);
    } finally {
        stopHealthPoll();
        backend.deviceHealth = original;
        Object.assign(state, previous);
    }
});

test('Linux health renders alert thresholds, heartbeat timing and missing telemetry', async () => {
    const get = documentWith(['healthTitle', 'healthContent']);
    const {openHealth, stopHealthPoll} = await import('../aitogy.click/frontend/js/dashboard/features.js');
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    const previous = {...state};
    const original = backend.deviceHealth;
    try {
        state.devices = [{id: 'base', name: 'Base 01', device_type: 'base_station'}];
        backend.deviceHealth = async () => ({
            online: false,
            heartbeat_interval_seconds: 15,
            stale_after_seconds: 45,
            system_info: {
                cpu: {usage_percent: 96, frequency_mhz: 1500},
                memory: {percent: 82},
                disk: {percent: 70, used_gb: 7, total_gb: 10},
                temperature: {celsius: 0},
            },
        });
        await openHealth('base');
        const html = get('healthContent').innerHTML;
        assert.match(html, /is-offline/);
        assert.match(html, /is-danger[^]*96\.0%/);
        assert.match(html, /is-warning[^]*82\.0%/);
        assert.match(html, /7 \/ 10 GB/);
        assert.match(html, /1500 MHz/);
        assert.match(html, /0\.0°C/);
        assert.match(html, /sau 3 heartbeat/);

        backend.deviceHealth = async () => ({online: true, system_info: {}});
        await openHealth('base');
        assert.match(get('healthContent').innerHTML, /Agent chưa gửi telemetry/);
        assert.match(get('healthContent').innerHTML, /health-meter is-unknown/);
    } finally {
        stopHealthPoll();
        backend.deviceHealth = original;
        Object.assign(state, previous);
    }
});

test('Rover inventory shows the GNSS broker and hides redacted NVS values', async () => {
    const get = documentWith(['inventoryTitle', 'inventoryContent']);
    const {openInventory} = await import('../aitogy.click/frontend/js/dashboard/features.js');
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    const previous = {...state};
    const original = backend.deviceInventory;
    try {
        state.devices = [{id: 'r1', name: 'Rover 01', device_type: 'rover_monitoring'}];
        backend.deviceInventory = async () => ({
            inventory: {
                serial: 'RV-01',
                transport_status: {mqtt_broker: 'aitogy.click'},
                system_info: {
                    ntrip: {version: '2.0', connected: true, correction_bytes: 0},
                    data_mqtt: {host: 'gnss.example', port: 8883, tls: true, connected: true},
                    nvs: {
                        inventory_supported: true,
                        entries: [
                            {namespace: 'mqtt', key: 'password', redacted: true, value_bytes: 9, value: 'secret123'},
                            {namespace: 'gps', key: 'binary', value_bytes: 3},
                            {namespace: 'gps', key: 'label', value: '<Rover>'},
                            {namespace: 'gps', key: 'state', read_error: 'unavailable'},
                        ],
                    },
                },
            },
        });
        await openInventory('r1');
        const html = get('inventoryContent').innerHTML;
        assert.match(html, /aitogy\.click/);
        assert.match(html, /TLS · gnss\.example:8883 · Đã kết nối/);
        assert.match(html, /Phiên bản NTRIP[^]*2\.0/);
        assert.match(html, /RTCM đã nhận[^]*0 byte/);
        assert.match(html, /Đã ẩn · 9 byte/);
        assert.match(html, /Dữ liệu nhị phân · 3 byte/);
        assert.match(html, /&lt;Rover&gt;/);
        assert.match(html, /Không đọc được: unavailable/);
        assert.doesNotMatch(html, /secret123/);

        backend.deviceInventory = async () => { throw new Error('<offline>'); };
        await openInventory('r1');
        assert.match(get('inventoryContent').innerHTML, /&lt;offline&gt;/);
    } finally {
        backend.deviceInventory = original;
        Object.assign(state, previous);
    }
});

test('device rows enter in sequence and stay still during a heartbeat refresh', async () => {
    const get = documentWith(['deviceList']);
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    const previous = {...state};
    const oldLocation = globalThis.location;
    try {
        globalThis.location = {pathname: '/devices', search: ''};
        Object.assign(state, {page: 1, pageSize: 2, devices: [{id: 'a'}, {id: 'b'}, {id: 'c'}]});
        renderDevices();
        assert.match(get('deviceList').innerHTML, /--device-row-delay:0ms[^]*--device-row-delay:42ms/);
        state.devices[0].status = 'online';
        renderDevices();
        assert.doesNotMatch(get('deviceList').innerHTML, /device-row-enter/);
        state.page = 2;
        renderDevices();
        assert.match(get('deviceList').innerHTML, /device-row-enter/);
    } finally {
        Object.assign(state, previous);
        globalThis.location = oldLocation;
    }
});

test('monitoring project drill-down and back animate only on view transitions', async () => {
    const panel = {hidden: false};
    const content = {
        innerHTML: '',
        closest(selector) { return selector === '#monitoringPanel' ? panel : null; },
    };
    const table = {hidden: true};
    const list = {innerHTML: ''};
    const nodes = {
        '#monitoringContent': content,
        '#monitoringDeviceTable': table,
        '#monitoringDeviceList': list,
        '#deviceTotals': {hidden: false},
    };
    globalThis.document = {
        activeElement: null,
        querySelector: (selector) => nodes[selector] ?? null,
    };
    panel.contains = () => false;
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    const previous = {...state};
    const oldLocation = globalThis.location;
    try {
        globalThis.location = {pathname: '/devices', search: '?type=monitoring'};
        Object.assign(state, {
            monitorProject: null,
            networks: [{id: 'p1', name: 'Mông Dương'}],
            devices: [{id: 'd1', network_id: 'p1', provisioned: true}],
        });
        renderDevices();
        assert.equal(table.hidden, true);
        assert.doesNotMatch(content.innerHTML, /monitoring-enter-/);

        state.monitorProject = 'p1';
        renderDevices();
        assert.equal(table.hidden, false);
        assert.match(content.innerHTML, /monitoring-heading monitoring-enter-forward/);
        assert.match(list.innerHTML, /device-row-enter/);

        renderDevices();
        assert.doesNotMatch(content.innerHTML, /monitoring-enter-/);
        assert.doesNotMatch(list.innerHTML, /device-row-enter/);

        state.monitorProject = null;
        renderDevices();
        assert.equal(table.hidden, true);
        assert.match(content.innerHTML, /monitoring-heading monitoring-enter-back/);
        assert.match(content.innerHTML, /monitoring-grid monitoring-enter-back/);
    } finally {
        Object.assign(state, previous);
        globalThis.location = oldLocation;
    }
});

test('device health separates network link (WIFI/4G) from data protocol (MQTT/WebSocket)', async () => {
    const get = documentWith(['deviceList', 'healthTitle', 'healthContent']);
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    const {openHealth, stopHealthPoll} = await import('../aitogy.click/frontend/js/dashboard/features.js');
    const {backend} = await import('../aitogy.click/frontend/js/api.js');
    const previous = {...state};
    const original = backend.deviceHealth;
    const baseInfo = {
        cpu: {usage_percent: 12}, memory: {percent: 30}, disk: {percent: 40},
        temperature: {celsius: 42}, uptime_seconds: 120,
    };
    try {
        state.devices = [
            {
                id: 'pi-wifi', status: 'online', provisioned: true, transport: 'mqtt',
                inventory: {system_info: {...baseInfo, cellular: {transport: 'WIFI'}}},
            },
            {
                id: 'pi-ws-only', status: 'online', provisioned: true, transport: 'websocket',
                inventory: {system_info: baseInfo},
            },
        ];
        renderDevices();
        const html = get('deviceList').innerHTML;
        assert.match(html, /<span>Mạng<\/span><strong>WIFI<\/strong>/);
        assert.match(html, /<span>Giao thức<\/span><strong>MQTT<\/strong>/);
        assert.match(html, /<span>Giao thức<\/span><strong>WebSocket<\/strong>/);
        assert.doesNotMatch(html, /<span>Mạng<\/span><strong>(MQTT|WEBSOCKET|WebSocket)<\/strong>/);

        backend.deviceHealth = async () => ({
            online: true,
            system_info: {...baseInfo, cellular: {transport: '4G'}},
        });
        await openHealth('pi-wifi');
        assert.match(get('healthContent').innerHTML, /<small>Mạng<\/small><strong>4G<\/strong>/);
        assert.match(get('healthContent').innerHTML, /<small>Giao thức<\/small><strong>MQTT<\/strong>/);

        state.devices = [
            {
                id: 'pi-no-rs485', device_type: 'environment_monitoring', status: 'online', provisioned: true, transport: 'mqtt',
                inventory: {
                    system_info: {
                        ...baseInfo,
                        cellular: {transport: 'WIFI'},
                        sensors: {water_level: {level_m: 0.324, pressure_kpa: 3.17}},
                        sensor_status: {connected: false, error: 'Chưa tìm thấy RS485'},
                        services: {
                            'water_sensor.service': {installed: false, active: false, state: 'not-found', sub_state: 'unknown'},
                            'geodetic-agent.service': {installed: true, active: true, state: 'active', sub_state: 'running'},
                        },
                    },
                },
            },
            {
                id: 'base-down', device_type: 'fixed_base', status: 'online', provisioned: true, transport: 'mqtt',
                inventory: {
                    system_info: {
                        ...baseInfo,
                        services: {
                            'water_sensor.service': {installed: false, active: false, state: 'not-found', sub_state: 'unknown'},
                            'geodetic-agent.service': {installed: true, active: false, state: 'failed', sub_state: 'failed'},
                        },
                    },
                },
            },
            {
                id: 'base-ok', device_type: 'fixed_base', status: 'online', provisioned: true, transport: 'websocket',
                inventory: {
                    system_info: {
                        ...baseInfo,
                        services: {
                            'geodetic-agent.service': {installed: true, active: true, state: 'active', sub_state: 'running'},
                        },
                    },
                },
            },
            {
                id: 'base-crash-loop', device_type: 'fixed_base', status: 'online', provisioned: true, transport: 'mqtt',
                inventory: {
                    system_info: {
                        ...baseInfo,
                        services: {
                            'geodetic-agent.service': {installed: true, active: false, state: 'activating', sub_state: 'auto-restart'},
                        },
                    },
                },
            },
        ];
        renderDevices();
        const renderedHtml = get('deviceList').innerHTML;
        assert.match(renderedHtml, /health-mini is-danger"><span>RS485<\/span><strong>Chưa tìm thấy RS485<\/strong>/);
        assert.match(renderedHtml, /health-mini is-danger"><span>Mực nước ngầm<\/span><strong>Mất kết nối<\/strong>/);
        assert.match(renderedHtml, /health-mini is-danger"><span>Dịch vụ Base<\/span><strong>Mất kết nối \(failed\)<\/strong>/);
        assert.match(renderedHtml, /health-mini is-ok"><span>Dịch vụ Base<\/span><strong>Hoạt động<\/strong>/);
        assert.match(renderedHtml, /health-mini is-danger"><span>Dịch vụ Base<\/span><strong>Lỗi \(auto-restart\)<\/strong>/);
        assert.doesNotMatch(renderedHtml, /0\.324 m/);
        backend.deviceHealth = async () => ({
            online: true,
            system_info: state.devices[0].inventory.system_info,
        });
        await openHealth('pi-no-rs485');
        assert.match(get('healthContent').innerHTML, /<small>Mực nước ngầm<\/small><strong>Mất kết nối<\/strong>/);
        assert.doesNotMatch(get('healthContent').innerHTML, /0\.324 m/);
    } finally {
        stopHealthPoll();
        backend.deviceHealth = original;
        Object.assign(state, previous);
    }
});
