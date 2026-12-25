import { backend } from '../api.js';
import { getToken } from '../auth.js';
import { $, newSessionId, state, wsUrl } from './state.js';

const ANSI_ESCAPE = /\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g;
const SYSTEMCTL_RESTART_CMD = /(?:^|[;&|$#]\s*)(?:sudo\s+)?systemctl\s+(?:restart|reload-or-restart|try-restart)\s+([^\s;&|]+)/;
const SERVICE_RESTART_CMD = /(?:^|[;&|$#]\s*)(?:sudo\s+)?service\s+([^\s;&|]+)\s+restart\b/;
const SETUP_SERVICE_CMD = /(?:^|[;&|$#]\s*)bash\s+agent\/setup-service\.sh\b/;
const SHELL_PROMPT_LINE = /^[^\s@]+@[^\s:]+:[^\n]*[$#]\s*$/;
const SUDO_PASSWORD_PROMPT = /\[sudo\]\s*password|password\s+for\s+/i;
const SUDO_WRONG_PASSWORD = /sorry,\s*try\s*again|incorrect\s*password|authentication\s*failure/i;
let commandBuffer = '';
let recentTerminalLine = '';
let restartStartedAt = 0;
let restartProgressTimer = 0;
let restartTimeoutTimer = 0;
let restartRetryTimer = 0;

function formatServiceLabel(serviceName) {
    if (/^agent(?:_connect)?(?:\.service)?$/i.test(String(serviceName || '').trim())) {
        return 'Aitogy Connect';
    }
    return serviceName;
}

function detectRestartService(line) {
    const trimmed = String(line || '').trim();
    if (!trimmed) return null;
    const sysMatch = trimmed.match(SYSTEMCTL_RESTART_CMD);
    if (sysMatch) return sysMatch[1];
    const svcMatch = trimmed.match(SERVICE_RESTART_CMD);
    if (svcMatch) return svcMatch[1];
    if (SETUP_SERVICE_CMD.test(trimmed)) return 'agent_connect.service';
    return null;
}

function writeTerminal(value) {
    const text = String(value ?? '');
    const clean = text.replace(ANSI_ESCAPE, '');
    for (const ch of clean) {
        if (ch === '\n' || ch === '\r') {
            if (state.restartingService && !state.awaitingSudoPassword) {
                const echoedService = detectRestartService(recentTerminalLine);
                if (echoedService && formatServiceLabel(echoedService) !== state.restartServiceDisplay) {
                    updateRestartServiceLabel(echoedService);
                }
            }
            recentTerminalLine = '';
        } else if (ch === '\b' || ch === '\x7f') {
            recentTerminalLine = recentTerminalLine.slice(0, -1);
        } else if (ch >= ' ') {
            recentTerminalLine = (recentTerminalLine + ch).slice(-300);
        }
    }
    if (state.restartingAgent || state.restartingService) {
        if (SUDO_WRONG_PASSWORD.test(clean) || SUDO_WRONG_PASSWORD.test(recentTerminalLine)) {
            showSudoPromptInOverlay('Mật khẩu sudo không đúng, vui lòng nhập lại.');
        } else if (SUDO_PASSWORD_PROMPT.test(clean) || SUDO_PASSWORD_PROMPT.test(recentTerminalLine)) {
            showSudoPromptInOverlay();
        }
    }
    if (state.restartingAgent) return;
    state.terminal?.write(text);
    if (state.restartingService && !state.awaitingSudoPassword) {
        if (Date.now() - restartStartedAt > 350 && SHELL_PROMPT_LINE.test(recentTerminalLine)) {
            finishRestartOverlay();
        }
    }
}

function clearRestartTimers() {
    window.clearInterval(restartProgressTimer);
    window.clearTimeout(restartTimeoutTimer);
    window.clearTimeout(restartRetryTimer);
    restartProgressTimer = 0;
    restartTimeoutTimer = 0;
    restartRetryTimer = 0;
}

function setRestartProgress(percent) {
    const rounded = Math.round(Math.max(0, Math.min(100, percent)));
    const bar = $('#terminalProgressBar');
    const pct = $('#terminalProgressPct');
    if (bar) bar.style.width = `${rounded}%`;
    if (pct) pct.textContent = `${rounded}%`;
}

function showSudoPromptInOverlay(errorText = '') {
    state.awaitingSudoPassword = true;
    clearRestartTimers();
    const form = $('#terminalSudoForm');
    const input = $('#terminalSudoInput');
    const err = $('#terminalSudoError');
    const progress = $('#terminalProgress');
    const desc = $('#terminalOverlayDesc');
    if (progress) progress.hidden = true;
    if (desc) desc.textContent = 'Nhập mật khẩu sudo trên Pi để tiếp tục khởi động lại…';
    if (err) {
        err.textContent = errorText;
        err.hidden = !errorText;
    }
    if (form) form.hidden = false;
    if (input) {
        input.value = '';
        input.focus();
    }
}

function startRestartTimers(isAgent) {
    clearRestartTimers();
    let pct = 12;
    setRestartProgress(pct);
    restartProgressTimer = window.setInterval(() => {
        pct = Math.min(88, pct + (pct < 55 ? 8 : 3));
        setRestartProgress(pct);
    }, isAgent ? 600 : 350);
    restartTimeoutTimer = window.setTimeout(() => {
        clearRestartTimers();
        if (state.restartingAgent) {
            state.restartingAgent = false;
            showDisconnected('Quá thời gian chờ khởi động lại — bấm Reconnect để thử lại');
        } else {
            state.restartingService = false;
            hideDisconnected();
            state.terminal?.focus();
        }
    }, isAgent ? 45000 : 25000);
}

function updateRestartServiceLabel(serviceName) {
    const isAgent = /^agent(?:_|$)/i.test(serviceName);
    const displayName = formatServiceLabel(serviceName);
    state.restartServiceDisplay = displayName;
    setTerminalState(isAgent ? 'Đang cập nhật Aitogy Connect…' : `Đang khởi động lại ${displayName}…`);
    const title = $('#terminalOverlayTitle');
    const desc = $('#terminalOverlayDesc');
    if (title) title.textContent = isAgent ? 'AITOGY CONNECT // UPDATING' : 'SYSTEM // RESTARTING';
    if (desc && !state.awaitingSudoPassword) {
        desc.textContent = isAgent
            ? 'Đang khởi động lại Aitogy Connect và đồng bộ lại phiên shell…'
            : `Đang khởi động lại dịch vụ ${displayName}…`;
    }
}

function startServiceRestartOverlay(serviceName) {
    const isAgent = /^agent(?:_|$)/i.test(serviceName);
    if (state.restartingAgent || state.restartingService) return;
    clearRestartTimers();
    restartStartedAt = Date.now();
    state.restartingAgent = isAgent;
    state.restartingService = !isAgent;
    state.awaitingSudoPassword = false;
    updateRestartServiceLabel(serviceName);
    const overlay = $('#terminalOverlay');
    const progress = $('#terminalProgress');
    const btn = $('#terminalReconnectBtn');
    const sudoForm = $('#terminalSudoForm');
    const sudoErr = $('#terminalSudoError');
    if (overlay) {
        overlay.classList.add('is-restarting');
        overlay.hidden = false;
    }
    if (sudoForm) sudoForm.hidden = true;
    if (sudoErr) sudoErr.hidden = true;
    if (progress) progress.hidden = false;
    if (btn) btn.hidden = true;
    startRestartTimers(isAgent);
}

function finishRestartOverlay() {
    if (!state.restartingAgent && !state.restartingService) {
        hideDisconnected();
        return;
    }
    const wasAgent = Boolean(state.restartingAgent);
    clearRestartTimers();
    state.restartingAgent = false;
    state.restartingService = false;
    state.awaitingSudoPassword = false;
    setRestartProgress(100);
    window.setTimeout(() => {
        hideDisconnected();
        if (wasAgent && !recentTerminalLine.trim()) sendInput('\r');
        state.terminal?.focus();
    }, 280);
}

export function setTerminalState(value, status = '') {
    const element = $('#terminalState');
    if (element) {
        element.textContent = value;
        if (status) {
            element.dataset.state = status;
        } else {
            delete element.dataset.state;
        }
    }
}

export function showDisconnected(reason = 'Phiên shell đã kết thúc') {
    if (state.restartingService) {
        state.restartingService = false;
        state.restartingAgent = true;
    }
    if (state.restartingAgent) {
        if (!restartRetryTimer && state.currentDeviceId) {
            restartRetryTimer = window.setTimeout(() => {
                restartRetryTimer = 0;
                if (state.restartingAgent && state.currentDeviceId) {
                    void openShell(state.currentDeviceId, state.currentDevices || [], {preserveRestartOverlay: true});
                }
            }, 2000);
        }
        return;
    }
    setTerminalState('Disconnected', 'disconnected');
    const overlay = $('#terminalOverlay');
    const title = $('#terminalOverlayTitle');
    const desc = $('#terminalOverlayDesc');
    const progress = $('#terminalProgress');
    const btn = $('#terminalReconnectBtn');
    if (overlay) overlay.classList.remove('is-restarting');
    if (title) title.textContent = 'Disconnected';
    if (desc) desc.textContent = reason;
    if (progress) progress.hidden = true;
    if (btn) {
        btn.hidden = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-arrow-clockwise" aria-hidden="true"></i><span>Reconnect</span>';
    }
    if (overlay) {
        overlay.hidden = false;
        btn?.focus();
    }
    bindReconnect();
}

export function hideDisconnected() {
    const overlay = $('#terminalOverlay');
    const progress = $('#terminalProgress');
    const btn = $('#terminalReconnectBtn');
    const sudoForm = $('#terminalSudoForm');
    const sudoErr = $('#terminalSudoError');
    if (overlay) {
        overlay.classList.remove('is-restarting');
        overlay.hidden = true;
    }
    if (progress) progress.hidden = true;
    if (sudoForm) sudoForm.hidden = true;
    if (sudoErr) sudoErr.hidden = true;
    if (btn) btn.hidden = false;
}

export function handleReconnect() {
    const btn = $('#terminalReconnectBtn');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="bi bi-arrow-clockwise terminal-spin" aria-hidden="true"></i><span>Đang kết nối lại…</span>';
    }
    let deviceId = state.currentDeviceId;
    let devices = state.currentDevices;
    if (!deviceId) {
        try {
            const raw = sessionStorage.getItem('aitogy_shell_device');
            if (raw) {
                const parsed = JSON.parse(raw);
                deviceId = parsed.id;
                devices = [parsed];
            }
        } catch (_) { /* Cached device data is optional; fall back to the displayed ID. */ }
    }
    if (!deviceId) {
        const rawId = $('#terminalDevice')?.textContent;
        if (rawId && rawId !== '—') {
            deviceId = rawId;
            devices = [{id: rawId, name: rawId}];
        }
    }
    if (deviceId) {
        void openShell(deviceId, devices);
    } else {
        showDisconnected('Không tìm thấy thiết bị để kết nối lại');
    }
}

function bindReconnect() {
    const btn = $('#terminalReconnectBtn');
    if (btn && !btn.dataset.bound) {
        btn.dataset.bound = 'true';
        btn.addEventListener('click', handleReconnect);
    }
    const sudoForm = $('#terminalSudoForm');
    if (sudoForm && !sudoForm.dataset.bound) {
        sudoForm.dataset.bound = 'true';
        sudoForm.addEventListener('submit', (event) => {
            event.preventDefault();
            const input = $('#terminalSudoInput');
            const pwd = input?.value || '';
            if (!pwd) {
                input?.focus();
                return;
            }
            state.awaitingSudoPassword = false;
            sudoForm.hidden = true;
            const err = $('#terminalSudoError');
            if (err) err.hidden = true;
            const progress = $('#terminalProgress');
            if (progress) progress.hidden = false;
            const desc = $('#terminalOverlayDesc');
            if (desc) {
                const name = state.restartServiceDisplay || 'Aitogy Connect';
                desc.textContent = state.restartingAgent
                    ? `Đang xác thực và khởi động lại ${name}…`
                    : `Đang xác thực và khởi động lại dịch vụ ${name}…`;
            }
            restartStartedAt = Date.now();
            startRestartTimers(Boolean(state.restartingAgent));
            sendInput(`${pwd}\r`);
        });
    }
}

if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bindReconnect);
    } else {
        bindReconnect();
    }
    window.addEventListener('keydown', (event) => {
        const overlay = $('#terminalOverlay');
        const btn = $('#terminalReconnectBtn');
        if (
            overlay && !overlay.hidden && !state.restartingAgent && !state.restartingService
            && btn && !btn.hidden && event.key === 'Enter'
        ) {
            event.preventDefault();
            handleReconnect();
        }
    });
}

function trackCommandInput(data) {
    for (const ch of String(data || '')) {
        if (ch === '\r' || ch === '\n') {
            const line = commandBuffer.trim();
            const echoed = recentTerminalLine.trim();
            commandBuffer = '';
            const serviceName = detectRestartService(echoed) || detectRestartService(line);
            if (serviceName) startServiceRestartOverlay(serviceName);
        } else if (ch === '\x7f' || ch === '\b') {
            commandBuffer = commandBuffer.slice(0, -1);
        } else if (ch === '\x03' || ch === '\x15') {
            commandBuffer = '';
        } else if (ch >= ' ') {
            commandBuffer += ch;
        }
    }
}

function sendInput(data) {
    trackCommandInput(data);
    if (state.channel?.readyState === 'open') {
        state.channel.send(JSON.stringify({type: 'input', data}));
    } else if (state.fallbackReady && state.socket?.readyState === WebSocket.OPEN) {
        state.socket.send(JSON.stringify({type: 'shell_input', session_id: state.sessionId, data}));
    }
}

function sendResize(columns = state.terminal?.cols, rows = state.terminal?.rows) {
    if (!columns || !rows) return;
    if (state.channel?.readyState === 'open') {
        state.channel.send(JSON.stringify({type: 'resize', cols: columns, rows}));
    } else if (state.fallbackReady && state.socket?.readyState === WebSocket.OPEN) {
        state.socket.send(JSON.stringify({type: 'shell_resize', session_id: state.sessionId, cols: columns, rows}));
    }
}

function mountTerminal() {
    if (!window.Terminal || !window.FitAddon?.FitAddon) throw new Error('Thư viện terminal chưa sẵn sàng. Hãy tải lại trang.');
    state.terminal?.dispose();
    state.terminalObserver?.disconnect();
    const terminal = new window.Terminal({
        cursorBlink: true,
        cursorStyle: 'block',
        fontFamily: '"DM Mono", monospace',
        fontSize: 14,
        lineHeight: 1.2,
        scrollback: 5000,
        macOptionIsMeta: true,
        macOptionClickForcesSelection: true,
        theme: {
            background: '#020808', foreground: '#d8f3ed', cursor: '#98f5c3',
            selectionBackground: '#315d58', green: '#98f5c3', brightGreen: '#b8ffd6',
        },
    });
    const fit = new window.FitAddon.FitAddon();
    terminal.loadAddon(fit);
    terminal.open($('#terminalOutput'));
    terminal.onData(sendInput);
    terminal.onResize(({cols, rows}) => sendResize(cols, rows));
    state.terminal = terminal;
    state.terminalFit = fit;
    state.terminalObserver = new ResizeObserver(() => fit.fit());
    state.terminalObserver.observe($('#terminalOutput'));
    const textarea = $('#terminalOutput')?.querySelector('.xterm-helper-textarea');
    if (textarea) {
        textarea.setAttribute('autocorrect', 'off');
        textarea.setAttribute('autocapitalize', 'off');
        textarea.setAttribute('autocomplete', 'off');
        textarea.setAttribute('spellcheck', 'false');
    }
    requestAnimationFrame(() => {
        fit.fit();
        terminal.focus();
    });
}

function startTunnelFallback() {
    if (state.fallback || state.socket?.readyState !== WebSocket.OPEN) {
        if (!state.fallbackReady && state.channel?.readyState !== 'open') {
            showDisconnected('Đường hầm không khả dụng');
        }
        return;
    }
    state.fallback = true;
    state.peer?.close();
    state.peer = null;
    state.channel = null;
    setTerminalState('Đang mở đường hầm WebSocket…');
    state.socket.send(JSON.stringify({type: 'shell_open', session_id: state.sessionId}));
}

async function sendOffer() {
    if (!state.peer || !state.socket) return;
    const offer = await state.peer.createOffer();
    await state.peer.setLocalDescription(offer);
    if (state.peer.iceGatheringState !== 'complete') {
        await new Promise((resolve) => {
            state.peer.onicegatheringstatechange = () => state.peer.iceGatheringState === 'complete' && resolve();
        });
    }
    state.socket.send(JSON.stringify({type: 'offer', session_id: state.sessionId, sdp: state.peer.localDescription.sdp}));
}

export function openShellWindow(deviceId, devices) {
    const device = devices.find((item) => item.id === deviceId);
    const windowName = `aitogy-shell-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const shellWindow = window.open(
        '/shell',
        windowName,
        'popup=yes,width=1200,height=760,resizable=yes,scrollbars=no',
    );
    if (!shellWindow) {
        window.alert('Trình duyệt đang chặn cửa sổ shell. Hãy cho phép pop-up cho trang này rồi thử lại.');
        return;
    }
    const trustedOrigin = location.origin;
    const launchTimeout = window.setTimeout(() => {
        window.removeEventListener('message', deliverShellLaunch);
    }, 10000);
    function deliverShellLaunch(event) {
        if (event.origin !== trustedOrigin || event.source !== shellWindow || event.data?.type !== 'aitogy-shell-ready') return;
        shellWindow.postMessage({
            type: 'aitogy-shell-launch',
            device: {id: deviceId, name: device?.name || ''},
        }, trustedOrigin);
        window.clearTimeout(launchTimeout);
        window.removeEventListener('message', deliverShellLaunch);
    }
    window.addEventListener('message', deliverShellLaunch);
}

export async function openShell(deviceId, devices = [], options = {}) {
    const preserveRestartOverlay = options?.preserveRestartOverlay === true;
    closeShell({ keepDialogOpen: true, preserveRestartOverlay });
    if (!preserveRestartOverlay) {
        clearRestartTimers();
        state.restartingAgent = false;
        state.restartingService = false;
        hideDisconnected();
    }
    state.currentDeviceId = deviceId;
    state.currentDevices = devices;
    const dialog = $('#terminalDialog');
    const device = devices.find((item) => item.id === deviceId);
    $('#terminalTitle').textContent = `Shell từ xa · ${device?.name || deviceId}`;
    $('#terminalDevice').textContent = deviceId;
    setTerminalState(preserveRestartOverlay ? 'Đang cập nhật Aitogy Connect…' : 'Đang chuẩn bị phiên riêng tư…');
    if (dialog && !dialog.open) dialog.showModal();

    try {
        mountTerminal();
        if (!preserveRestartOverlay) {
            writeTerminal('\x1b[38;5;115mAitogy Connect đang mở shell riêng tư…\x1b[0m\r\n');
        }
        state.fallback = false;
        state.fallbackReady = false;
        const config = await backend.deviceSession(deviceId);
        state.sessionId = config.session_id || newSessionId();
        state.sessionToken = config.session_token || '';
        const token = getToken();
        const query = new URLSearchParams({
            session_id: state.sessionId,
            session_token: state.sessionToken,
        });
        if (token) query.set('token', token);
        const signalingPath = `${config.signaling_path}?${query}`;
        const supportsRtc = typeof window.RTCPeerConnection === 'function';

        if (supportsRtc) {
            state.peer = new RTCPeerConnection({iceServers: config.ice_servers || []});
            state.channel = state.peer.createDataChannel('shell');
            state.channel.onopen = () => {
                window.clearTimeout(state.fallbackTimer);
                finishRestartOverlay();
                setTerminalState('Đã kết nối · trực tiếp / TURN', 'connected');
                sendResize();
                state.terminal?.focus();
            };
            state.channel.onmessage = (event) => writeTerminal(event.data);
            state.channel.onclose = () => {
                if (!state.fallback) showDisconnected('Phiên đã đóng');
            };
            const peer = state.peer;
            peer.onconnectionstatechange = () => {
                if (['failed', 'disconnected', 'closed'].includes(peer.connectionState)) startTunnelFallback();
            };
        }

        state.socket = new WebSocket(wsUrl(signalingPath));
        state.socket.onmessage = async (event) => {
            let message;
            try {
                message = JSON.parse(event.data);
            } catch {
                writeTerminal('\r\n[signaling] Nhận được dữ liệu signaling không hợp lệ.\r\n');
                return;
            }
            if (!state.fallback && state.peer && message.type === 'signal' && message.payload?.type === 'answer' && message.payload.session_id === state.sessionId) {
                await state.peer.setRemoteDescription(message.payload);
            }
            if (message.type === 'tunnel_ready' && message.session_id === state.sessionId) {
                state.fallbackReady = true;
                finishRestartOverlay();
                setTerminalState('Đã kết nối · đường hầm WebSocket', 'connected');
                sendResize();
                state.terminal?.focus();
            }
            if (message.type === 'tunnel_output' && message.session_id === state.sessionId) writeTerminal(message.data || '');
            if (message.type === 'tunnel_exit' && message.session_id === state.sessionId) {
                state.fallbackReady = false;
                showDisconnected('Phiên đã đóng');
            }
            if (message.type === 'tunnel_error' && state.fallback) {
                state.fallbackReady = false;
                showDisconnected('Đường hầm không khả dụng');
                writeTerminal(`\r\n[tunnel] ${message.detail}\r\n`);
            }
            if (message.type === 'session_revoked') {
                showDisconnected('Phiên đã bị thu hồi');
                state.channel?.close();
                state.peer?.close();
            }
            if (message.type === 'error') writeTerminal(`\r\n[signaling] ${message.detail}\r\n`);
        };
        state.socket.onopen = async () => {
            if (!supportsRtc) return startTunnelFallback();
            state.fallbackTimer = window.setTimeout(startTunnelFallback, 8000);
            try {
                await sendOffer();
            } catch {
                startTunnelFallback();
            }
        };
        state.socket.onclose = () => {
            window.clearTimeout(state.fallbackTimer);
            if (!state.fallbackReady && state.channel?.readyState !== 'open') {
                showDisconnected('Mất kết nối kênh signaling');
            }
        };
        state.socket.onerror = () => {
            window.clearTimeout(state.fallbackTimer);
            showDisconnected('Kênh signaling không khả dụng');
        };
    } catch (error) {
        showDisconnected('Không thể tạo phiên');
        writeTerminal(`\r\n${error.message}\r\n`);
    }
}

export function closeShell(options) {
    if (options && typeof options.preventDefault === 'function') {
        options.preventDefault();
    }
    const keepDialog = options?.keepDialogOpen === true;
    const preserveRestartOverlay = options?.preserveRestartOverlay === true;
    const dialog = $('#terminalDialog');
    if (!keepDialog) {
        if (dialog?.open) dialog.close();
        clearRestartTimers();
        state.restartingAgent = false;
        state.restartingService = false;
        hideDisconnected();
    } else if (!preserveRestartOverlay) {
        clearRestartTimers();
        state.restartingAgent = false;
        state.restartingService = false;
    }

    window.clearTimeout(state.fallbackTimer);
    const channel = state.channel;
    const peer = state.peer;
    const socket = state.socket;
    const observer = state.terminalObserver;
    const terminal = state.terminal;
    const sessionId = state.sessionId;
    const shouldNotify = state.fallback && socket?.readyState === WebSocket.OPEN;

    state.channel = null;
    state.peer = null;
    state.socket = null;
    state.sessionId = null;
    state.sessionToken = null;
    state.fallback = false;
    state.fallbackReady = false;
    state.terminal = null;
    state.terminalFit = null;
    state.terminalObserver = null;

    try {
        if (shouldNotify) socket.send(JSON.stringify({type: 'shell_close', session_id: sessionId}));
    } catch { /* Closing the UI must not depend on transport cleanup. */ }
    try { channel?.close(); } catch { /* Already closed. */ }
    try { peer?.close(); } catch { /* Already closed. */ }
    try { socket?.close(); } catch { /* Already closed. */ }
    try { observer?.disconnect(); } catch { /* Already disconnected. */ }
    try { terminal?.dispose(); } catch { /* Already disposed. */ }
}
