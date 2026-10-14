import { closeShell, openShell } from './shell.js';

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
    const deviceId = String(event.data.device?.id || '');
    const deviceName = String(event.data.device?.name || deviceId);
    if (!deviceId) return;
    launched = true;
    window.clearInterval(readyTimer);
    window.clearTimeout(launchTimeout);
    window.opener = null;
    openShell(deviceId, [{id: deviceId, name: deviceName}]);
});

if (!window.opener) {
    window.clearInterval(readyTimer);
    window.clearTimeout(launchTimeout);
    dialog?.showModal();
    document.getElementById('terminalState').textContent = 'Hãy mở shell từ trang Thiết bị để tạo phiên riêng tư.';
}
