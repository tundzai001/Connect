import { backend, clearAuthToken, getAuthToken } from './api.js';

(() => {
    function setTheme(theme, persist = true) {
        const validTheme = theme === 'dark' ? 'dark' : 'light';
        document.documentElement.dataset.theme = validTheme;
        if (persist) {
            try { localStorage.setItem('theme', validTheme); } catch (_) {}
        }
        const themeColor = validTheme === 'dark' ? '#071a1c' : '#f4f8f7';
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

    if (window.matchMedia) {
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem('theme')) setTheme(e.matches ? 'dark' : 'light', false);
        });
    }

    window.addEventListener('storage', (e) => {
        if (e.key === 'theme' && (e.newValue === 'dark' || e.newValue === 'light')) {
            setTheme(e.newValue, false);
        }
    });

    const form = document.querySelector('#loginForm');
    if (!form) return;

    const error = document.querySelector('#loginError');
    const button = form.querySelector('button[type="submit"]');

    const rememberLabel = document.createElement('label');
    rememberLabel.className = 'login-remember';
    rememberLabel.setAttribute('for', 'rememberMe');
    const rememberInput = document.createElement('input');
    rememberInput.id = 'rememberMe';
    rememberInput.name = 'remember';
    rememberInput.type = 'checkbox';
    const rememberSpan = document.createElement('span');
    rememberSpan.textContent = 'Ghi nhớ đăng nhập';
    rememberLabel.append(rememberInput, rememberSpan);
    button.before(rememberLabel);

    const url = new URL(window.location.href);
    let redirect = '/dashboard';
    const rawNext = url.searchParams.get('next');
    if (rawNext === '/devices') redirect = '/devices';
    else if (rawNext === '/mobile-base') redirect = '/mobile-base';
    else if (rawNext === '/management') redirect = '/management';
    else if (rawNext === '/shell') redirect = '/shell';

    const existingToken = getAuthToken();
    if (existingToken) {
        backend.publicUser().then((response) => {
            if (response.ok) {
                window.location.replace(redirect);
            } else if (response.status === 401 || response.status === 403) {
                clearAuthToken();
            }
        }).catch(() => {});
    }

    // Remove credentials accidentally supplied by old clients or password-manager autofill.
    const sensitiveParams = ['email', 'password', 'username', 'pass', 'token', 'access_token', 'refresh_token'];
    let hadSensitiveParams = false;
    for (const name of sensitiveParams) {
        if (url.searchParams.has(name)) {
            url.searchParams.delete(name);
            hadSensitiveParams = true;
        }
    }
    if (hadSensitiveParams) {
        window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);
    }

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        error.hidden = true;
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        try {
            const response = await backend.login(form.action, form.elements.username.value, form.elements.password.value);
            const body = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(body.detail || body.message || 'Tên đăng nhập hoặc mật khẩu không đúng.');

            const remember = Boolean(rememberInput.checked);
            const targetStorage = remember ? globalThis.localStorage : globalThis.sessionStorage;
            const otherStorage = remember ? globalThis.sessionStorage : globalThis.localStorage;
            otherStorage?.removeItem('aitogy_access_token');
            otherStorage?.removeItem('aitogy_user');

            if (body.access_token) targetStorage?.setItem('aitogy_access_token', body.access_token);
            if (body.user) targetStorage?.setItem('aitogy_user', JSON.stringify(body.user));
            window.location.assign(redirect);
        } catch (cause) {
            error.textContent = cause.message === 'Invalid credentials' ? 'Tên đăng nhập hoặc mật khẩu không đúng.' : cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
            button.removeAttribute('aria-busy');
        }
    });
})();
