import api from './api';
export const registerUser = async ({username, email, password}) => {
    const response = await api.post('/auth/register', {username: username.trim(), email: email.trim().toLowerCase(), password});
    return response.data;
};
export const loginUser = async (email, password) => {
    const form = new URLSearchParams({username: email.trim().toLowerCase(), password});
    const {data} = await api.post('/auth/login', form, {headers: {'Content-Type': 'application/x-www-form-urlencoded'}});
    if (typeof data?.access_token !== 'string' || !data.access_token.trim()) throw new Error('Invalid authentication response');
    return data;
};
export const getCurrentUser = async () => (await api.get('/auth/me')).data;
