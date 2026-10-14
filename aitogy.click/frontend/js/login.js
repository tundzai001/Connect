(() => {
    const form = document.querySelector('#loginForm');
    if (!form) return;

    const error = document.querySelector('#loginError');
    const button = form.querySelector('button[type="submit"]');
    const url = new URL(window.location.href);
    const next = url.searchParams.get('next');
    const redirect = next && next.startsWith('/') && !next.startsWith('//') ? next : '/dashboard';

    // Remove credentials accidentally supplied by old clients or password-manager autofill.
    // This cannot erase already-created server logs, but prevents continued browser/referrer leakage.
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
            const response = await fetch(form.action, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({username: form.elements.username.value, password: form.elements.password.value}),
            });
            const body = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(body.detail || body.message || 'Tên đăng nhập hoặc mật khẩu không đúng.');
            if (body.access_token) localStorage.setItem('aitogy_access_token', body.access_token);
            if (body.user) localStorage.setItem('aitogy_user', JSON.stringify(body.user));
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
