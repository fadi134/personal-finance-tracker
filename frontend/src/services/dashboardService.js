import api from "./api";

export const getDashboardSummary = async () => {
    const response = await api.get("/dashboard/summary");
    return response.data;
};

export const getCategorySummary = async () => {
    const response = await api.get("/dashboard/categories");
    return response.data;
};

export const getMonthlySummary = async () => {
    const response = await api.get("/dashboard/monthly");
    return response.data;
};

export const getRecentTransactions = async () => {
    const response = await api.get("/dashboard/recent");
    return response.data;
};

