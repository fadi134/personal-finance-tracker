// Fetch every server page before applying existing client-side filters.
export async function collectPages(fetchPage, {limit = 1000, signal} = {}) {
    const rows = [];
    const seen = new Set();
    for (let offset = 0; ; offset += limit) {
        signal?.throwIfAborted();
        const page = await fetchPage({limit, offset}, signal);
        if (!Array.isArray(page) || page.length > limit) throw new Error('Invalid transaction page');
        for (const row of page) {
            if (row?.id == null || seen.has(row.id)) throw new Error('Transaction list changed while loading. Please retry.');
            seen.add(row.id);
            rows.push(row);
        }
        if (page.length < limit) return rows;
    }
}
