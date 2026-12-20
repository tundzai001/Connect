import { closeShell, openShell } from './shell.js';

function setTheme(theme, persist = true) {
    const validTheme = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.dataset.theme = validTheme;
    if (persist) {
        try { localStorage.setItem('theme', validTheme); } catch (_) {}
    }
    const themeColor = validTheme === 'dark' ? '#071114' : '#f4f8f7';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeColor);
    const toggle = document.querySelector('#theme-toggle');
    if (toggle) {
        toggle.setAttribute('aria-label', validTheme === 'dark' ? 'Chuyển giao diện sáng' : 'Chuyển giao diện tối');
        toggle.setAttribute('aria-pressed', String(validTheme === 'dark'));
    }
    window.dispatchEvent(new CustomEvent('themeChanged', { detail: { theme: validTheme } }));
}

const storedTheme = localStorage.getItem('theme');
const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
setTheme(storedTheme || (systemDark ? 'dark' : 'light'), false);

document.querySelector('#theme-toggle')?.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    setTheme(next, true);
});

window.addEventListener('storage', (e) => {
    if (e.key === 'theme' && (e.newValue === 'dark' || e.newValue === 'light')) {
        setTheme(e.newValue, false);
    }
});

const closeButton = document.getElementById('closeTerminal');
const dialog = document.getElementById('terminalDialog');
const trustedOrigin = location.origin;
let launched = false;

function closeWindow(event) {
    closeShell(event);
    window.close();
}

closeButton?.addEventListener('click', closeWindow);
dialog?.addEventListener('cancel', closeWindow);
window.addEventListener('beforeunload', () => closeShell());

const readyTimer = window.setInterval(() => {
    window.opener?.postMessage({type: 'aitogy-shell-ready'}, trustedOrigin);
}, 250);
const launchTimeout = window.setTimeout(() => {
    if (launched) return;
    window.clearInterval(readyTimer);
    dialog?.showModal();
    document.getElementById('terminalState').textContent = 'Không nhận được phiên riêng tư. Hãy mở shell lại từ trang Thiết bị.';
}, 10000);

window.addEventListener('message', (event) => {
    const opener = window.opener;
    if (launched || !opener || event.origin !== trustedOrigin || event.source !== opener || event.data?.type !== 'aitogy-shell-launch') return;
    const deviceId = String(event.data.device?.id || '').replace(/[^A-Za-z0-9_.:-]/g, '').slice(0, 64);
    const deviceName = String(event.data.device?.name || deviceId).replace(/[\u0000-\u001f\u007f<>]/g, '').slice(0, 128);
    if (!deviceId) return;
    launched = true;
    window.clearInterval(readyTimer);
    window.clearTimeout(launchTimeout);
    window.opener = null;
    try {
        sessionStorage.setItem('aitogy_shell_device', JSON.stringify({id: deviceId, name: deviceName}));
    } catch (_) { /* Reload recovery is optional when session storage is unavailable. */ }
    void openShell(deviceId, [{id: deviceId, name: deviceName}]);
});

if (!window.opener) {
    window.clearInterval(readyTimer);
    window.clearTimeout(launchTimeout);
    let cachedDevice = null;
    try {
        const raw = sessionStorage.getItem('aitogy_shell_device');
        if (raw) cachedDevice = JSON.parse(raw);
    } catch (_) { /* Invalid or inaccessible saved data is treated as no saved session. */ }
    if (cachedDevice?.id) {
        launched = true;
        void openShell(cachedDevice.id, [cachedDevice]);
    } else {
        dialog?.showModal();
        document.getElementById('terminalState').textContent = 'Hãy mở shell từ trang Thiết bị để tạo phiên riêng tư.';
    }
}
