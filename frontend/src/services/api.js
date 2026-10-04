import axios from "axios";

const API_BASE_URL = "http://127.0.0.1:8000";

const api = axios.create({
    baseURL: API_BASE_URL,
});

// Automatically attach JWT token
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem("finance_token");

        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }

        return config;
    },
    (error) => Promise.reject(error)
);
api.interceptors.response.use(
    (response) => response,
    (error) => {

        if (error.response?.status === 401) {

            localStorage.removeItem("finance_token");
            localStorage.removeItem("login_time");

            window.location.href = "/login";

        }

        return Promise.reject(error);
    }
);
export default api;