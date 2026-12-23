import api from './api';
export const getBudgetCategories = async () => (await api.get('/budgets/categories')).data.categories;
export const getBudgets = async month => (await api.get('/budgets', {params:{month}})).data;
export const getBudgetHistory = async (start_month,end_month) => (await api.get('/budgets/history',{params:{start_month,end_month}})).data;
export const createBudget = async data => (await api.post('/budgets',data)).data;
export const updateBudget = async (id,data) => (await api.patch(`/budgets/${id}`,data)).data;
export const deleteBudget = async id => {await api.delete(`/budgets/${id}`);};
