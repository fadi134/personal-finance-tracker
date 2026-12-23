import api from './api';
export async function uploadPDF(file, bank, password = '', token = '') {
    const form = new FormData();
    form.append('file', file); form.append('bank', bank);
    if (password) form.append('password', password);
    if (token) form.append('ocr_preview_token', token);
    return (await api.post('/import/pdf', form)).data;
}
export async function uploadCSV(file, skipInvalid = false) {
    const form = new FormData(); form.append('file', file);
    return (await api.post('/import/csv', form, {params:{skip_invalid:skipInvalid}})).data;
}
