import { clearToken, getToken } from './auth.js';
export { clearAuthToken, clearToken, getAuthToken, getToken, hasToken, isRemembered, setToken } from './auth.js';

const errorTranslations = [
    [/invalid username or password/i, 'Tên tài khoản hoặc mật khẩu không đúng.'],
    [/invalid access token|authentication required/i, 'Phiên đăng nhập đã hết hạn.'],
    [/administrator access required/i, 'Bạn cần quyền quản trị viên để thực hiện thao tác này.'],
    [/insufficient network permissions/i, 'Bạn không có đủ quyền trong dự án này.'],
    [/name is required and too long/i, 'Tên không được để trống và không dài quá 160 ký tự.'],
    [/valid email is required/i, 'Vui lòng nhập địa chỉ email hợp lệ.'],
    [/network not found/i, 'Không tìm thấy dự án.'],
    [/group not found/i, 'Không tìm thấy cụm.'],
    [/device not found/i, 'Không tìm thấy thiết bị.'],
    [/agent is not connected/i, 'Agent chưa kết nối kênh điều khiển. Vui lòng kiểm tra MQTT và thử lại.'],
    [/device control channel unavailable/i, 'Không gửi được lệnh tới agent. Vui lòng kiểm tra kết nối MQTT.'],
    [/shell access requires explicit permission/i, 'Bạn chưa được cấp quyền mở shell. Hãy liên hệ quản trị viên dự án.'],
    [/activation request is no longer current/i, 'Yêu cầu kích hoạt cũ không còn hiệu lực. Vui lòng gửi yêu cầu mới.'],
    [/another activation is already in progress/i, 'Agent đang được kích hoạt bằng tên khác. Vui lòng chờ hoàn tất rồi làm mới.'],
    [/device is already provisioned/i, 'Agent đã được thiết lập. Vui lòng làm mới danh sách thiết bị.'],
    [/command not found/i, 'Không tìm thấy trạng thái lệnh thiết lập.'],
    [/member not found/i, 'Không tìm thấy thành viên.'],
    [/invitation not found/i, 'Không tìm thấy lời mời.'],
    [/invitation expired/i, 'Lời mời đã hết hạn.'],
    [/user already owns the network/i, 'Người dùng này đã là chủ sở hữu của dự án.'],
    [/network owner cannot be removed/i, 'Không thể xóa chủ sở hữu dự án.'],
    [/only the owner can/i, 'Chỉ chủ sở hữu mới có quyền thực hiện thao tác này.'],
    [/administrators may only manage members/i, 'Quản trị viên chỉ có thể quản lý thành viên thường.'],
];

function localizeError(message, status) {
    const value = String(message || '').trim();
    const match = errorTranslations.find(([pattern]) => pattern.test(value));
    if (match) return String(match[1]);
    if (/^request failed/i.test(value)) return `Không thể hoàn tất yêu cầu (${status}).`;
    return value || 'Đã xảy ra lỗi. Vui lòng thử lại.';
}

export async function api(path, options = {}) {
    const isForm = options.body instanceof FormData || options.isFormData;
    const headers = isForm ? { ...options.headers } : { 'Content-Type': 'application/json', ...options.headers };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    // Dashboard calls stay same-origin; the server's CORS allowlist is only for approved external clients.
    const { timeoutMs = 15000, ...fetchOptions } = options;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
    let response;
    let body;
    try {
        response = await fetch(path, { ...fetchOptions, headers, credentials: 'same-origin', signal: controller.signal });
        try {
            body = await response.json();
        } catch (cause) {
            if (controller.signal.aborted) throw cause;
            body = {};
        }
    } catch (cause) {
        if (controller.signal.aborted) throw new Error('Máy chủ phản hồi quá lâu. Vui lòng thử lại.');
        if (cause instanceof TypeError) throw new Error('Không kết nối được máy chủ. Vui lòng kiểm tra mạng và thử lại.');
        throw cause;
    } finally {
        window.clearTimeout(timeout);
    }
    if (response.status === 401) {
        clearToken().catch(() => {});
        window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
    if (!response.ok) {
        const error = new Error(localizeError(body.detail || body.message, response.status));
        error.status = response.status;
        throw error;
    }
    return body;
}


const encoded = (value) => encodeURIComponent(value);
const payload = (method, data) => ({method, body: JSON.stringify(data)});

export function createBackend(request = api) {
    const device = (id) => `/api/devices/${encoded(id)}`;
    const network = (id) => `/api/networks/${encoded(id)}`;
    const group = (id) => `/api/groups/${encoded(id)}`;
    return {
        currentUser: () => request('/api/auth/me'),
        health: () => request('/health/ready'),
        devices: (query = '') => request(`/api/devices${query}`),
        device: (id, options) => request(device(id), options),
        deviceHealth: (id) => request(`${device(id)}/health`),
        deviceInventory: (id) => request(`${device(id)}/inventory`),
        deviceTags: (id) => request(`${device(id)}/tags`),
        saveDeviceTags: (id, tags) => request(`${device(id)}/tags`, payload('POST', {tags})),
        saveSensorConfig: (id, config) => request(`${device(id)}/sensor-config`, payload('POST', config)),
        deviceSession: (id) => request(`${device(id)}/session`, {method: 'POST'}),
        provisionDevice: (id, data) => request(`${device(id)}/provision`, payload('POST', data)),
        renameDevice: (id, name) => request(`${device(id)}/rename`, payload('POST', {name})),
        placeDevice: (id, groupId, networkId) => request(`${device(id)}/placement`, payload('PUT', {group_id: groupId, network_id: networkId})),
        removeDevice: (id) => request(device(id), {method: 'DELETE'}),
        createPairingToken: (networkId, groupId, deviceType, deviceId) => request('/api/tokens/create', payload('POST', {network_id: networkId, group_id: groupId, device_type: deviceType, device_id: deviceId})),
        auditEvents: (query = '') => request(`/api/audit-events${query}`),
        networks: () => request('/api/networks'),
        createNetwork: (name) => request('/api/networks', payload('POST', {name})),
        renameNetwork: (id, name) => request(network(id), payload('PATCH', {name})),
        removeNetwork: (id) => request(network(id), {method: 'DELETE'}),
        groups: (id) => request(`${network(id)}/groups`),
        createGroup: (id, name) => request(`${network(id)}/groups`, payload('POST', {name})),
        renameGroup: (id, name) => request(group(id), payload('PATCH', {name})),
        removeGroup: (id) => request(group(id), {method: 'DELETE'}),
        members: (id) => request(`${network(id)}/members`),
        invitations: (id) => request(`${network(id)}/invitations`),
        addMember: (id, invite, data) => request(`${network(id)}/${invite ? 'invitations' : 'users'}`, payload('POST', data)),
        removeMember: (id, userId) => request(`${network(id)}/members/${encoded(userId)}`, {method: 'DELETE'}),
        cancelInvitation: (id, inviteId) => request(`${network(id)}/invitations/${encoded(inviteId)}`, {method: 'DELETE'}),
        updateMember: (id, userId, shell, roleChange, value, extra = {}) => request(`${network(id)}/members/${encoded(userId)}${shell ? '/sudo' : ''}`, payload(roleChange ? 'PATCH' : 'PUT', roleChange ? {role: value, ...extra} : {allowed: value})),
        syncFirmware: (target) => request(`/api/admin/firmware/sync/${encoded(target)}`, {method: 'POST'}),
        baseFirmwareReleases: () => request('/api/admin/firmware/releases'),
        deleteBaseFirmwareRelease: (version) => request(`/api/admin/firmware/releases/${encoded(version)}`, {method: 'DELETE'}),
        firmwareLatest: () => request('/api/firmware/latest', {publicRequest: true}),
        firmwareDownloadUrl: (filename) => `/api/firmware/download/${encoded(filename)}`,
        uploadFirmware: (formData) => request('/api/admin/firmware/upload', {method: 'POST', body: formData, isFormData: true}),
        roverNtrip: (id) => request(`${device(id)}/rover/ntrip`),
        saveRoverNtrip: (id, data) => request(`${device(id)}/rover/ntrip`, payload('PUT', data)),
        resetRover: (id) => request(`${device(id)}/rover/reset`, {method: 'POST'}),
        finalizeRoverReset: (id, commandId) => request(`${device(id)}/rover/reset/finalize`, payload('POST', {command_id: commandId})),
        resetDevice: (id) => request(`${device(id)}/reset`, {method: 'POST'}),
        finalizeDeviceReset: (id, commandId) => request(`${device(id)}/reset/finalize`, payload('POST', {command_id: commandId})),
        deleteDevice: (id) => request(`${device(id)}?purge=true`, {method: 'DELETE'}),
        restartBaseService: (id, sudoPassword = '') => request(`${device(id)}/base/restart`, payload('POST', sudoPassword ? {sudo_password: sudoPassword} : {})),
        roverFirmwareLatest: () => request('/api/rover/firmware/latest'),
        roverFirmwareReleases: () => request('/api/admin/rover/firmware/releases'),
        deleteRoverFirmwareRelease: (version) => request(`/api/admin/rover/firmware/releases/${encoded(version)}`, {method: 'DELETE'}),
        uploadRoverFirmware: (formData) => request('/api/admin/rover/firmware/upload', {method: 'POST', body: formData, isFormData: true}),
        updateRoverFirmware: (id) => request(`${device(id)}/rover/firmware/update`, {method: 'POST', timeoutMs: 180000}),
        updateWaterFirmware: (id, body) => request(`${device(id)}/water-level/firmware/update`, {method: 'POST', body, timeoutMs: 180000}),
        waterOtaKey: (id) => request(`${device(id)}/water-level/ota-key`),
        command: (id, options) => request(`/api/commands/${encoded(id)}`, options),
        login: (url, username, password, remember = false) => {
            const payload = { username, password };
            if (remember) payload.remember = true;
            return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', body: JSON.stringify(payload) });
        },
        logout: () => fetch('/api/auth/logout', {method: 'POST', credentials: 'same-origin'}),
        publicUser: () => {
            const token = getToken();
            const headers = token ? { Authorization: `Bearer ${token}` } : {};
            return fetch('/api/auth/me', { headers, credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(8000) });
        },
        publicSummary: (signal) => fetch('/api/public/dashboard-summary', {signal, cache: 'no-store'}),
        exportAudit: (token) => fetch('/api/audit-events/export.csv', {headers: token ? {Authorization: `Bearer ${token}`} : {}}),
    };
}

export const backend = createBackend();

export async function waitForCommand(commandId, {timeoutMs = 65000} = {}) {
    if (!commandId) throw new Error('Máy chủ không trả về mã lệnh. Vui lòng làm mới trạng thái agent.');
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        const command = await backend.command(commandId, {
            timeoutMs: Math.min(15000, deadline - Date.now()),
        });
        if (command.status === 'completed') return command;
        const errors = {
            failed: 'Agent không hoàn tất lệnh. Vui lòng kiểm tra agent và thử lại.',
            unavailable: 'Không gửi được lệnh tới agent. Vui lòng kiểm tra kết nối.',
            expired: 'Lệnh đã hết hạn. Bạn có thể gửi lại yêu cầu.',
        };
        if (errors[command.status]) {
            const error = new Error(errors[command.status]);
            error.terminal = true;
            error.commandStatus = command.status;
            error.commandResult = command.result || null;
            throw error;
        }
        await new Promise(resolve => window.setTimeout(resolve, Math.min(800, Math.max(0, deadline - Date.now()))));
    }
    throw new Error('Chưa nhận được xác nhận từ agent. Vui lòng kiểm tra lại trạng thái.');
}
