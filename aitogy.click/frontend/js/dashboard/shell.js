import { api } from './api.js';
import { $, newSessionId, state, wsUrl } from './state.js';

function writeTerminal(value) {
    state.terminal?.write(String(value ?? ''));
}

function setTerminalState(value) {
    const element = $('#terminalState');
    if (element) element.textContent = value;
}

function sendInput(data) {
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
    if (state.fallback || !state.socket || state.socket.readyState !== WebSocket.OPEN) return;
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

export async function openShell(deviceId, devices) {
    closeShell();
    const dialog = $('#terminalDialog');
    const device = devices.find((item) => item.id === deviceId);
    $('#terminalTitle').textContent = `Shell từ xa · ${device?.name || deviceId}`;
    $('#terminalDevice').textContent = deviceId;
    setTerminalState('Đang chuẩn bị phiên riêng tư…');
    dialog.showModal();

    try {
        mountTerminal();
        writeTerminal('\x1b[38;5;115mAitogy Connect đang mở shell riêng tư…\x1b[0m\r\n');
        state.fallback = false;
        state.fallbackReady = false;
        const config = await api(`/api/devices/${encodeURIComponent(deviceId)}/session`);
        state.sessionId = config.session_id || newSessionId();
        state.sessionToken = config.session_token || '';
        const token = localStorage.getItem('aitogy_access_token');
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
                setTerminalState('Đã kết nối · trực tiếp / TURN');
                sendResize();
                state.terminal?.focus();
            };
            state.channel.onmessage = (event) => writeTerminal(event.data);
            state.channel.onclose = () => { if (!state.fallback) setTerminalState('Phiên đã đóng'); };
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
                setTerminalState('Đã kết nối · đường hầm WebSocket');
                sendResize();
                state.terminal?.focus();
            }
            if (message.type === 'tunnel_output' && message.session_id === state.sessionId) writeTerminal(message.data || '');
            if (message.type === 'tunnel_exit' && message.session_id === state.sessionId) {
                state.fallbackReady = false;
                setTerminalState('Phiên đã đóng');
            }
            if (message.type === 'tunnel_error' && state.fallback) {
                state.fallbackReady = false;
                setTerminalState('Đường hầm không khả dụng');
                writeTerminal(`\r\n[tunnel] ${message.detail}\r\n`);
            }
            if (message.type === 'session_revoked') {
                setTerminalState('Phiên đã bị thu hồi');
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
        state.socket.onerror = () => {
            window.clearTimeout(state.fallbackTimer);
            setTerminalState('Kênh signaling không khả dụng');
        };
    } catch (error) {
        setTerminalState('Không thể tạo phiên');
        writeTerminal(`\r\n${error.message}\r\n`);
    }
}

export function closeShell(event) {
    event?.preventDefault?.();
    const dialog = $('#terminalDialog');
    if (dialog?.open) dialog.close();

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
