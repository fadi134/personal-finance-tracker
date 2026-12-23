import api from './api';
const root = '/transactions';
export const reviewGroups = async (sort, signal) => (await api.get(`${root}/review-groups`, {params:{sort}, signal})).data;
export const applyGroup = async (transaction_ids, category) => (await api.post(`${root}/review-groups/apply`, {transaction_ids, category})).data;
export const reviewRows = async (offset, signal) => (await api.get(`${root}/`, {params:{needs_review:true, limit:50, offset}, signal})).data;
export const spotCheck = async (source, signal) => (await api.get(`${root}/spot-check`, {params:{n:30, source:source || undefined}, signal})).data;
export const confirmSpot = async (id) => (await api.post(`${root}/spot-check/confirm`, {transaction_ids:[id]})).data;
export const recategorize = async apply => (await api.post(`${root}/recategorize`, null, {params:{apply}})).data;
