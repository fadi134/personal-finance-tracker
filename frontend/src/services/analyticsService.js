import api from "./api";

export const getSummary = async () => {
    const response = await api.get("/dashboard/summary");
    return response.data;
};

export const getCategories = async () => {
    const response = await api.get("/dashboard/categories");
    return response.data;
};

export const getMonthly = async () => {
    const response = await api.get("/dashboard/monthly");
    return response.data;
};