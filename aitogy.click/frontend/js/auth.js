const TOKEN_KEY = 'aitogy_access_token';
const USER_KEY = 'aitogy_user';

export function getAuthToken() {
    try {
        const local = globalThis.localStorage?.getItem(TOKEN_KEY);
        if (local) return local;
        return globalThis.sessionStorage?.getItem(TOKEN_KEY) || null;
    } catch (_) {
        return null;
    }
}

export function getAuthUser() {
    try {
        const raw = globalThis.localStorage?.getItem(USER_KEY) || globalThis.sessionStorage?.getItem(USER_KEY);
        return raw ? JSON.parse(raw) : null;
    } catch (_) {
        return null;
    }
}

export function isRemembered() {
    try {
        return Boolean(globalThis.localStorage?.getItem(TOKEN_KEY));
    } catch (_) {
        return false;
    }
}

export function saveAuthSession(accessToken, user, remember = false) {
    try {
        const targetStorage = remember ? globalThis.localStorage : globalThis.sessionStorage;
        const otherStorage = remember ? globalThis.sessionStorage : globalThis.localStorage;
        otherStorage?.removeItem(TOKEN_KEY);
        otherStorage?.removeItem(USER_KEY);

        if (accessToken) targetStorage?.setItem(TOKEN_KEY, accessToken);
        if (user) targetStorage?.setItem(USER_KEY, JSON.stringify(user));
    } catch (_) {}
}

export function clearAuthToken() {
    try {
        globalThis.localStorage?.removeItem(TOKEN_KEY);
        globalThis.localStorage?.removeItem(USER_KEY);
        globalThis.sessionStorage?.removeItem(TOKEN_KEY);
        globalThis.sessionStorage?.removeItem(USER_KEY);
    } catch (_) {}
}
