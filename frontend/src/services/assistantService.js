import api from './api';
import { questionPayload, readAnswer } from '../utils/assistant';
export async function askAssistant(question, signal) {
    const {data} = await api.post('/assistant/chat', questionPayload(question), {signal});
    return readAnswer(data);
}
