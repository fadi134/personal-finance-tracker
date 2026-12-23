export function validateFile(file, type) {
    if (!file) return 'Select a statement first.';
    if (!file.name.toLowerCase().endsWith(`.${type}`)) return `Select a ${type.toUpperCase()} file.`;
    if (!file.size) return 'The file is empty.';
    if (file.size > (type === 'pdf' ? 10 : 5)*1024*1024) return 'File exceeds the upload size limit.';
    return '';
}
export function importSummary(result, type) {
    if (result.confirmation_required) return null;
    const s = type === 'csv' ? result.summary : result;
    if (!s || typeof s.imported !== 'number') throw new Error('Unexpected import response');
    return {parsed: type === 'csv' ? s.total_rows : s.parsed, imported:s.imported, duplicates:type === 'csv' ? s.duplicates : s.skipped_duplicates, merged:s.merged_with_manual, failed:s.failed, review:result.needs_review};
}
