import api from './api';
export async function getExpensePrediction(months, signal) {
    if (![1,2,3].includes(months)) throw new Error('Invalid forecast horizon');
    const {data} = await api.get('/dashboard/expense-prediction', {params:{months}, signal});
    return data;
}
