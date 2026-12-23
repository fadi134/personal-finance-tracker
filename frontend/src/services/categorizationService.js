import api from './api';
export async function suggestCategory(description, transaction_type, signal) {
    return (await api.post('/transactions/suggest-category', { description, transaction_type }, { signal })).data;
}
export async function getCategorizationReport(signal) {
    return (await api.get('/transactions/categorization-report', { signal })).data;
}
