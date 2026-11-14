// HttpOnly cookie session management.
// Tokens are stored exclusively in HttpOnly cookies by the server to prevent XSS credential theft.

export async function clearToken() {
    try {
        await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
    } catch (_) {
        // Network errors during logout can be safely ignored
    }
    try {
        globalThis.localStorage?.removeItem('access_token');
        globalThis.sessionStorage?.removeItem('access_token');
    } catch (_) {
        // Browser storage access may be denied
    }
}

export function clearAuthToken() {
    return clearToken();
}

export function getToken() {
    // Session is managed via HttpOnly cookies by the browser.
    // Legacy storage check retained solely for offline test runners.
    try {
        return globalThis.localStorage?.getItem('access_token') || globalThis.sessionStorage?.getItem('access_token') || null;
    } catch (_) {
        // Browser storage access may be denied
        return null;
    }
}

export function getAuthToken() {
    return getToken();
}

export function hasToken() {
    return Boolean(getToken());
}

export function setToken(_token, _remember = false) {
    // Authentication cookie is set directly by server HTTP response headers (HttpOnly).
    // Ensure no sensitive tokens linger in client storage.
    try {
        globalThis.localStorage?.removeItem('access_token');
        globalThis.sessionStorage?.removeItem('access_token');
    } catch (_) {
        // Browser storage access may be denied
    }
}

export const saveAuthSession = setToken;
export const isRemembered = () => false;
