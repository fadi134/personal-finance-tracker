export function validateAnalyticsRange(start, end) {
    if (!start || !end) return 'Select both dates.';
    const days = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
    if (!Number.isFinite(days) || days < 1 || days > 1830) return 'Select a range of 1 to 1830 days.';
    if (start < '1900-01-01' || end > '9998-12-31') return 'Dates must be between 1900 and 9998.';
    return '';
}
export const money = value => value == null ? '—' : new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR'}).format(value);
export const percent = value => value == null ? '—' : `${Number(value).toFixed(1)}%`;
