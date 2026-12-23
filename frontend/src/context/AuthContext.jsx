import { createContext, useContext, useEffect, useState, useSyncExternalStore } from 'react';
import { getToken, saveToken, removeToken, subscribeToken } from '../utils/auth';
import { loginUser, getCurrentUser } from '../services/authService';
import { getApiError } from '../utils/apiError';
const AuthContext = createContext(null);
export function AuthProvider({children}) {
    const token = useSyncExternalStore(subscribeToken, getToken);
    const [session, setSession] = useState(null);
    const [attempt, setAttempt] = useState(0);
    useEffect(() => {
        if (!token) return;
        let active = true;
        getCurrentUser().then(user => {
            if (active && getToken() === token) setSession({token, attempt, user});
        }).catch(error => {
            if (active && getToken() === token) setSession({token, attempt, error: getApiError(error, 'Unable to verify your session.')});
        });
        return () => { active = false; };
    }, [token, attempt]);
    const verified = session?.token === token && session?.attempt === attempt ? session : null;
    const status = !token ? 'anonymous' : !verified ? 'checking' : verified.error ? 'error' : 'authenticated';
    const login = async (email, password) => {
        const {access_token} = await loginUser(email, password);
        setSession(null);
        saveToken(access_token);
        setAttempt(n => n + 1);
    };
    const logout = () => { setSession(null); removeToken(); };
    return <AuthContext.Provider value={{status, user: status === 'authenticated' ? verified.user : null, error: verified?.error, login, logout, retry: () => setAttempt(n => n + 1)}}>{children}</AuthContext.Provider>;
}
export function useAuth() {
    const value = useContext(AuthContext);
    if (!value) throw new Error('AuthProvider is missing');
    return value;
}
