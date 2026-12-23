import {getApiError} from './apiError.js';
const fallbacks = {
    400:'Invalid statement or request. Check the file and settings.',
    401:'Your session is invalid or expired. Sign in again.',
    409:'OCR preview no longer matches. Request a fresh preview.',
    413:'The statement exceeds the upload size limit.',
    422:'Statement validation failed. Check the reported errors.',
    503:'Service temporarily unavailable. Try again later.',
    500:'Unexpected server error. Check Transactions before retrying.'
};
export function classifyImportError(error, confirming=false) {
    const status=error?.response?.status;
    const detail=error?.response?.data?.detail;
    const message=getApiError(error, fallbacks[status] || 'Import failed or its outcome is uncertain. Check Transactions before retrying.');
    const signal=`${detail?.code || ''} ${message}`;
    const databaseBusy=status===503 && /database|\bdb[_ -]|sqlite|contention|locked/i.test(signal);
    const ocrUnavailable=status===503 && !databaseBusy && /ocr|tesseract/i.test(signal);
    const refreshPreview=confirming && (status===409 || ([400,422].includes(status) && /expir|preview|token/i.test(signal)));
    return {message:databaseBusy?`${message} Please retry after a short wait.`:ocrUnavailable?`${message} OCR is unavailable; retry when it is restored.`:message,
        databaseBusy,ocrUnavailable,refreshPreview,
        details:[...(Array.isArray(detail?.errors)?detail.errors:[]),...(Array.isArray(detail?.warnings)?detail.warnings:[])]};
}
export function isOcrPreview(data) {
    return data?.confirmation_required===true && Array.isArray(data.transactions) && typeof data.ocr_preview_token==='string' && data.ocr_preview_token.trim().length>0;
}
