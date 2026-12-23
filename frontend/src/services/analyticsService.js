export {
    getDashboardSummary as getSummary,
    getCategorySummary as getCategories,
    getMonthlySummary as getMonthly,
} from "./dashboardService";

import api from './api';
export async function getAdvancedAnalytics(params, signal) {
    const { data } = await api.get('/dashboard/analytics', { params, signal });
    return data;
}
