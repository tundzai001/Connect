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
    if (match) return match[1];
    if (/^request failed/i.test(value)) return `Không thể hoàn tất yêu cầu (${status}).`;
    return value || 'Đã xảy ra lỗi. Vui lòng thử lại.';
}

export async function api(path, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    const token = localStorage.getItem('aitogy_access_token');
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
        localStorage.removeItem('aitogy_access_token');
        window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
    if (!response.ok) {
        const error = new Error(localizeError(body.detail || body.message, response.status));
        error.status = response.status;
        throw error;
    }
    return body;
}


export async function waitForCommand(commandId, {timeoutMs = 65000} = {}) {
    if (!commandId) throw new Error('Máy chủ không trả về mã lệnh. Vui lòng làm mới trạng thái agent.');
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        const command = await api(`/api/commands/${encodeURIComponent(commandId)}`, {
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
            throw error;
        }
        await new Promise(resolve => window.setTimeout(resolve, Math.min(800, Math.max(0, deadline - Date.now()))));
    }
    throw new Error('Chưa nhận được xác nhận từ agent. Vui lòng kiểm tra lại trạng thái.');
}
