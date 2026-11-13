const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function setTheme(theme, persist = true) {
    const validTheme = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.dataset.theme = validTheme;
    if (persist) {
        try {
            localStorage.setItem('theme', validTheme);
        } catch (_) {}
    }
    const themeColor = validTheme === 'dark' ? '#071a1c' : '#f4f8f7';
    $('meta[name="theme-color"]')?.setAttribute('content', themeColor);
    const toggle = $('#theme-toggle');
    if (toggle) {
        toggle.setAttribute('aria-label', validTheme === 'dark' ? 'Chuyển giao diện sáng' : 'Chuyển giao diện tối');
        toggle.setAttribute('aria-pressed', String(validTheme === 'dark'));
    }
    window.dispatchEvent(new CustomEvent('themeChanged', { detail: { theme: validTheme } }));
}

function setupAuthLinks() {
    const links = [$('#auth-link'), $('#mobile-auth-link')].filter(Boolean);
    let checking = false;
    const refresh = async () => {
        if (checking) return;
        checking = true;
        try {
            const response = await fetch('/api/auth/me', {
                credentials: 'same-origin',
                cache: 'no-store',
                signal: AbortSignal.timeout(8000),
            });
            let label, href;
            if (response.ok) {
                const data = await response.json();
                const user = data.user || data;
                label = user.full_name || user.username || 'Tài khoản';
                href = '/dashboard';
            } else if (response.status === 401 || response.status === 403) {
                label = 'Đăng nhập';
                href = '/login?next=%2Fdashboard';
            } else return;
            for (const link of links) {
                link.textContent = label;
                link.href = href;
            }
        } catch (_) {
            // Keep the default account link while session status is unavailable.
        } finally {
            checking = false;
        }
    };
    void refresh();
    window.addEventListener('pageshow', (event) => { if (event.persisted) void refresh(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
}

function setupHeader() {
    const stored = localStorage.getItem('theme');
    const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    const initialTheme = stored || (systemDark ? 'dark' : 'light');
    setTheme(initialTheme, false);

    // Watch for OS theme changes if user has not explicitly set a preference
    if (window.matchMedia) {
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem('theme')) {
                setTheme(e.matches ? 'dark' : 'light', false);
            }
        });
    }

    // Sync across browser tabs
    window.addEventListener('storage', (e) => {
        if (e.key === 'theme' && (e.newValue === 'dark' || e.newValue === 'light')) {
            setTheme(e.newValue, false);
        }
    });

    setupAuthLinks();

    const header = $('.site-header');
    const menu = $('#mobile-menu');
    const toggle = $('#menu-toggle');
    let lastFocused = null;

    const focusable = () => $$('a[href], button:not([disabled])', menu);

    const close = () => {
        if (!menu || menu.hidden) return;
        menu.hidden = true;
        toggle?.setAttribute('aria-expanded', 'false');
        toggle?.setAttribute('aria-label', 'Mở trình đơn');
        document.body.classList.remove('menu-open');
        (lastFocused || toggle)?.focus();
    };

    const open = () => {
        lastFocused = document.activeElement;
        menu.hidden = false;
        toggle?.setAttribute('aria-expanded', 'true');
        toggle?.setAttribute('aria-label', 'Đóng trình đơn');
        document.body.classList.add('menu-open');
        focusable()[0]?.focus();
    };

    toggle?.addEventListener('click', () => (menu?.hidden ? open() : close()));
    menu?.addEventListener('click', (event) => {
        if (event.target.closest('a')) close();
    });

    document.addEventListener('keydown', (event) => {
        if (menu?.hidden) return;
        if (event.key === 'Escape') return close();
        if (event.key !== 'Tab') return;
        const items = focusable();
        if (!items.length) return;
        const first = items[0], last = items.at(-1);
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    });

    $('#theme-toggle')?.addEventListener('click', () => {
        const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        setTheme(next, true);
    });

    let headerScrolled = false;
    const syncHeader = () => {
        const next = window.scrollY > 12;
        if (next !== headerScrolled) {
            headerScrolled = next;
            header?.classList.toggle('scrolled', next);
        }
    };
    window.addEventListener('scroll', syncHeader, { passive: true });
    syncHeader();
}

function setupMetrics() {
    const keys = ['total', 'online', 'stale', 'offline'];
    const grid = $('#metric-grid');
    const status = $('#metrics-status');
    const statusText = $('span:nth-child(2)', status);
    const retry = $('#metrics-retry');
    let controller;

    const setState = (state, message, retryable = false) => {
        if (!status) return;
        status.dataset.state = state;
        if (statusText) statusText.textContent = message;
        if (retry) retry.hidden = !retryable;
        if (grid) grid.setAttribute('aria-busy', state === 'loading' ? 'true' : 'false');
    };

    const load = async () => {
        controller?.abort();
        controller = new AbortController();
        setState('loading', 'Đang tải trạng thái fleet…');
        keys.forEach((key) => {
            const el = $(`#stations-${key}`);
            if (el) el.textContent = '—';
        });

        let timeout;
        try {
            timeout = setTimeout(() => controller?.abort(), 10000);
            const response = await fetch('/api/public/dashboard-summary', {
                signal: controller.signal,
                cache: 'no-store',
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            const stations = data?.stations || data?.devices || {};
            const total = Number(stations.total);

            if (!total) {
                keys.forEach((key) => {
                    const el = $(`#stations-${key}`);
                    if (el) el.textContent = '0';
                });
                setState('ready', 'Chưa có thiết bị nào trong fleet');
                return;
            }

            keys.forEach((key) => {
                const el = $(`#stations-${key}`);
                const val = Number(stations[key]);
                if (el) el.textContent = Number.isFinite(val) ? new Intl.NumberFormat('vi-VN').format(val) : '—';
            });

            const updatedAt = data.updated_at ? new Date(data.updated_at) : new Date();
            const stale = !Number.isFinite(updatedAt.getTime()) || Date.now() - updatedAt.getTime() > 15 * 60 * 1000;
            const formatted = Number.isFinite(updatedAt.getTime())
                ? new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' }).format(updatedAt)
                : 'không rõ thời điểm';
            setState(stale ? 'stale' : 'ready', stale ? `Dữ liệu có thể đã cũ · ${formatted}` : `Cập nhật ${formatted}`, stale);
        } catch (error) {
            keys.forEach((key) => {
                const el = $(`#stations-${key}`);
                if (el && el.textContent === '—') el.textContent = '0';
            });
            setState('error', error.name === 'AbortError' ? 'Không thể tải trạng thái fleet' : 'Mất kết nối với dịch vụ điều khiển', true);
        } finally {
            clearTimeout(timeout);
        }
    };

    retry?.addEventListener('click', load);
    void load();
}

export { setupHeader, setupMetrics, setTheme };
