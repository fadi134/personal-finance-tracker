import { useEffect, useState } from 'react';
import { getCategorizationReport } from '../services/categorizationService';
import { confidenceLabel } from '../utils/categoryConfidence';
export default function CategorizationReport({ revision }) {
    const [report, setReport] = useState(null);
    const [error, setError] = useState(false);
    const [retry, setRetry] = useState(0);
    useEffect(() => {
        const controller = new AbortController();
        setReport(null); setError(false);
        getCategorizationReport(controller.signal).then(data => {
            if (!controller.signal.aborted) setReport(data);
        }).catch(() => { if (!controller.signal.aborted) setError(true); });
        return () => controller.abort();
    }, [revision, retry]);
    return <section className="card border-0 shadow-sm mb-4"><div className="card-body">
        <div className="d-flex justify-content-between align-items-center"><h5>Categorization coverage</h5><button className="btn btn-outline-secondary btn-sm" onClick={() => setRetry(n => n + 1)}>Refresh</button></div>
        {error ? <p className="text-danger mb-0">Report unavailable. Try refreshing.</p> : !report ? <p className="text-muted mb-0">Loading report…</p> : <>
            <div className="row g-3 my-1">{[['Total transactions', report.total], ['Confirmed by you', report.confirmed_by_user], ['Needs review', report.needs_review?.count]].map(([label, value]) => <div className="col-md-4" key={label}><div className="bg-light rounded p-3"><div className="small text-muted">{label}</div><strong className="fs-4">{value ?? '—'}</strong></div></div>)}</div>
            <div className="d-flex flex-wrap gap-2 my-3">{Object.entries(report.by_category_source ?? {}).map(([source, item]) => <span className="badge bg-light text-dark border" key={source}>{source}: {item.count} ({confidenceLabel(item.share)})</span>)}</div>
            <p className="small text-muted mb-0">Coverage describes how categories were assigned, not prediction accuracy.</p>
        </>}
    </div></section>;
}
