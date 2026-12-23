import { useEffect, useState } from 'react';
import { suggestCategory } from '../services/categorizationService';
import { confidenceLabel } from '../utils/categoryConfidence';

export default function CategorySuggestion({ description, type, categories, ready, onChoose, saving }) {
    const [result, setResult] = useState(null);
    const [retry, setRetry] = useState(0);
    const query = description.trim();
    const key = JSON.stringify([query, type, retry]);
    useEffect(() => {
        if (!query || query.length > 255) return;
        const controller = new AbortController();
        const timer = setTimeout(async () => {
            try {
                const data = await suggestCategory(query, type, controller.signal);
                if (!controller.signal.aborted) setResult({ key, data });
            } catch {
                if (!controller.signal.aborted) setResult({ key, error: true });
            }
        }, 450);
        return () => { clearTimeout(timer); controller.abort(); };
    }, [query, type, key]);
    if (!query || query.length > 255) return null;
    const current = result?.key === key ? result : null;
    const data = current?.data;
    return <div className="border rounded p-3 mb-3" aria-live="polite">
        <strong>Category suggestion</strong>
        {!current ? <div className="text-muted small">Checking description…</div> : current.error ? <div className="small text-danger">Suggestion unavailable. <button type="button" className="btn btn-link btn-sm" onClick={() => setRetry(n => n + 1)}>Retry</button></div> : <>
            <div>{data.category} · {data.source} · Confidence: {confidenceLabel(data.confidence)}</div>
            <div className="small text-muted">{data.reason}</div>
            {data.needs_review && <div className="text-warning small">Review recommended</div>}
            <button type="button" className="btn btn-outline-primary btn-sm mt-2" disabled={saving || !ready || !categories.includes(data.category)} onClick={() => onChoose(data.category)}>Use as my category</button>
            <div className="small text-muted mt-1">Or leave automatic categorization selected to let the backend decide at save time.</div>
        </>}
    </div>;
}
