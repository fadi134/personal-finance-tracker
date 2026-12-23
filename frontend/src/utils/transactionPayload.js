export function transactionPayload(form, original) {
    const payload = {};
    for (const key of ['date', 'description', 'amount', 'transaction_type', 'category', 'source', 'notes']) {
        let value = form[key];
        if (key === 'amount') value = Number(value);
        if (key === 'category') value = value || null;
        if (key === 'notes') value = value || null;
        const old = key === 'amount' ? Number(original?.[key]) : original?.[key] ?? null;
        if (!original || value !== old) payload[key] = value;
    }
    return payload;
}
