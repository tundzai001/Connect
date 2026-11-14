const ACCESS_TOKEN_KEY = 'access_token';

export function getToken() {
    try {
        return globalThis.localStorage?.getItem(ACCESS_TOKEN_KEY) || globalThis.sessionStorage?.getItem(ACCESS_TOKEN_KEY) || null;
    } catch (_) {
        return null;
    }
}

export function hasToken() {
    return Boolean(getToken());
}

export function setToken(token, remember = false) {
    if (!token) return;
    try {
        const primaryStore = remember ? globalThis.localStorage : globalThis.sessionStorage;
        const secondaryStore = remember ? globalThis.sessionStorage : globalThis.localStorage;
        primaryStore?.setItem(ACCESS_TOKEN_KEY, token);
        secondaryStore?.removeItem(ACCESS_TOKEN_KEY);
    } catch (_) {}
}

export function clearToken() {
    try {
        globalThis.localStorage?.removeItem(ACCESS_TOKEN_KEY);
        globalThis.sessionStorage?.removeItem(ACCESS_TOKEN_KEY);
    } catch (_) {}
}

export function isRemembered() {
    try {
        return Boolean(globalThis.localStorage?.getItem(ACCESS_TOKEN_KEY));
    } catch (_) {
        return false;
    }
}

// Backward-compatible aliases
export const getAuthToken = getToken;
export const clearAuthToken = clearToken;
export const saveAuthSession = (token, userOrRemember, maybeRemember) => {
    const remember = typeof userOrRemember === 'boolean' ? userOrRemember : Boolean(maybeRemember);
    setToken(token, remember);
};
