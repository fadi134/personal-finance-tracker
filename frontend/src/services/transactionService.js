import api from "./api";

import { collectPages } from '../utils/pagination';
export const getTransactions = (signal) => collectPages(async (params, requestSignal) => {
    return (await api.get('/transactions/', {params, signal: requestSignal})).data;
}, {signal});

export const addTransaction = async (transaction) => {
    const response = await api.post("/transactions/", transaction);
    return response.data;
};

export const updateTransaction = async (id, transaction) => {
    const response = await api.put(`/transactions/${id}`, transaction, { params: { apply_to_similar: false } });
    return response.data;
};

export const deleteTransaction = async (id) => {
    const response = await api.delete(`/transactions/${id}`);
    return response.data;
};