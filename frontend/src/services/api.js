import axios from 'axios';
import { getToken, invalidateToken } from '../utils/auth';
const api = axios.create({baseURL: import.meta.env.VITE_API_BASE_URL || '/api'});
const isPublicAuth = config => ['/auth/login', '/auth/register'].includes(config?.url);
api.interceptors.request.use(config => {
    const token = getToken();
    if (token && !isPublicAuth(config)) config.headers.Authorization = `Bearer ${token}`;
    return config;
});
api.interceptors.response.use(response => response, error => {
    if (error.response?.status === 401 && !isPublicAuth(error.config)) {
        invalidateToken(error.config?.headers?.Authorization);
    }
    return Promise.reject(error);
});
export default api;
