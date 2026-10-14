export const state = {
    devices: [],
    query: '',
    statusFilter: '',
    networkId: '',
    groupId: '',
    page: 1,
    pageSize: 10,
    socket: null,
    peer: null,
    channel: null,
    sessionId: null,
    sessionToken: null,
    fallback: false,
    fallbackReady: false,
    fallbackTimer: null,
    terminal: null,
    terminalFit: null,
    terminalObserver: null,
    provisioningDeviceId: null,
    healthDeviceId: null,
    managingDeviceId: null,
    networks: [],
    groups: [],
};

export const $ = (selector) => document.querySelector(selector);

export function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (character) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;',
    })[character]);
}

export function deviceOnline(device) {
    return device.status === 'online';
}

export function relativeTime(value) {
    if (!value) return 'Chưa từng kết nối';
    const timestamp = new Date(value).getTime();
    if (Number.isNaN(timestamp)) return 'Không rõ';
    const seconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
    if (seconds < 60) return seconds < 5 ? 'Vừa xong' : `${seconds} giây trước`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)} phút trước`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)} giờ trước`;
    return `${Math.floor(seconds / 86400)} ngày trước`;
}

export function newSessionId() {
    return window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function wsUrl(path) {
    return `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}${path}`;
}
