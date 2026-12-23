export const examples = ['How much did I spend this month?', 'How much did I spend last month?', 'Am I over budget?', 'What is my savings rate?', 'Predict expenses next month', 'What if I reduce food spending by 20% for 6 months?'];
export function questionPayload(value) {
    const question = value.trim();
    if (!question || question.length > 500) throw new Error('Enter a question of 1–500 characters.');
    return {question};
}
export function readAnswer(data) {
    if (typeof data?.answer !== 'string' || !data.answer.trim()) throw new Error('Invalid assistant response.');
    return {answer: data.answer, status: data.status, suggestions: Array.isArray(data.suggested_questions) ? data.suggested_questions.filter(s => typeof s === 'string' && s.trim() && s.length <= 500) : [], warnings: Array.isArray(data.warnings) ? data.warnings.filter(s => typeof s === 'string') : [], evidence: data.evidence};
}
