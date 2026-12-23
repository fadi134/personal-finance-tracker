export const TOKEN_KEY = 'finance_token';
const listeners = new Set();
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const saveToken = (token) => {
    if (typeof token !== 'string' || !token.trim()) throw new Error('Invalid access token');
    localStorage.setItem(TOKEN_KEY, token);
    listeners.forEach(fn => fn());
};
export const removeToken = () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem('login_time');
    listeners.forEach(fn => fn());
};
export const isAuthenticated = () => !!getToken();
export function subscribeToken(fn) {
    listeners.add(fn);
    const onStorage = e => { if (e.key === TOKEN_KEY || e.key === null) fn(); };
    window.addEventListener('storage', onStorage);
    return () => { listeners.delete(fn); window.removeEventListener('storage', onStorage); };
}
export function invalidateToken(sentToken) {
    const current = getToken();
    if (current && sentToken === `Bearer ${current}`) { removeToken(); return true; }
    return false;
}
