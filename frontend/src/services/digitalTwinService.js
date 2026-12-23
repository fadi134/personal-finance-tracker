import api from './api';
export async function getDigitalTwin(signal) {
    const {data} = await api.get('/digital-twin/profile', {signal});
    return data;
}
export async function simulateDigitalTwin(payload, signal) {
    const {data} = await api.post('/digital-twin/simulate', payload, {signal});
    return data;
}
