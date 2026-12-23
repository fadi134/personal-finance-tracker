import {useEffect, useRef, useState} from 'react';
import MainLayout from '../layouts/MainLayout';
import CategorizationReport from '../components/CategorizationReport';
import {getCategories} from '../services/categoryService';
import {updateTransaction} from '../services/transactionService';
import {getApiError} from '../utils/apiError';
import * as review from '../services/reviewService';

const money = value => Number(value).toLocaleString('en-IN', {style:'currency', currency:'INR'});
function CategoryAction({direction, suggested, busy, onApply, label='Save category'}) {
    const [options,setOptions] = useState([]);
    const [category,setCategory] = useState('');
    const [error,setError] = useState('');
    const [retry,setRetry] = useState(0);
    useEffect(() => {
        let active = true;
        setOptions([]); setCategory(''); setError('');
        getCategories(direction).then(data => {
            if (!Array.isArray(data)) throw new Error('Invalid categories');
            if (active) {setOptions(data); setCategory(data.includes(suggested) ? suggested : '');}
        }).catch(e => {if(active) setError(getApiError(e,'Categories unavailable'));});
        return () => {active=false;};
    },[direction,suggested,retry]);
    return <div className="d-flex flex-wrap gap-2 align-items-center mt-2">
        <select aria-label="Category" className="form-select w-auto" value={category} disabled={busy || !options.length} onChange={e=>setCategory(e.target.value)}><option value="">Select category</option>{options.map(c=><option key={c}>{c}</option>)}</select>
        <button className="btn btn-primary btn-sm" disabled={busy || !options.includes(category)} onClick={()=>onApply(category)}>{label}</button>
        {error && <span className="text-danger">{error} <button className="btn btn-link btn-sm" onClick={()=>setRetry(n=>n+1)}>Retry</button></span>}
    </div>;
}
export default function ReviewCentre(){
    const [tab,setTab]=useState('groups');
    const [sort,setSort]=useState('count');
    const [source,setSource]=useState('');
    const [offset,setOffset]=useState(0);
    const [revision,setRevision]=useState(0);
    const [data,setData]=useState(null);
    const [error,setError]=useState('');
    const [notice,setNotice]=useState('');
    const [busy,setBusy]=useState(false);
    const [preview,setPreview]=useState(null);
    const lock=useRef(false);
    useEffect(()=>{
        const controller=new AbortController();
        const signal=controller.signal;
        setData(null);setError('');
        const request=tab==='groups'?review.reviewGroups(sort,signal):tab==='rows'?review.reviewRows(offset,signal):tab==='spot'?review.spotCheck(source,signal):Promise.resolve({});
        request.then(result=>{if(!signal.aborted)setData(result);}).catch(e=>{if(!signal.aborted)setError(getApiError(e,'Unable to load review data.'));});
        return ()=>controller.abort();
    },[tab,sort,source,offset,revision]);
    async function run(action, message, refresh=true){
        if(lock.current)return;
        lock.current=true;setBusy(true);setError('');setNotice('');
        try {const result=await action();setNotice(message(result));if(refresh){setPreview(null);setRevision(n=>n+1);}}
        catch(e){setError(getApiError(e,'Request failed. Refresh before retrying if the outcome is uncertain.'));}
        finally{lock.current=false;setBusy(false);}
    }
    function groupApply(group,category){
        if(group.transaction_ids.length>500){setError('This group exceeds the 500-row API limit. Review individual transactions instead.');return;}
        if(!window.confirm(`Apply ${category} to ${group.transaction_ids.length} selected transactions? Other unconfirmed transactions with the same payee may also be updated and merchant spellings remembered.`))return;
        run(()=>review.applyGroup(group.transaction_ids,category),r=>`Updated ${r.updated}; additionally updated ${r.also_updated}; skipped ${r.skipped}; remembered ${r.remembered}.`);
    }
    const groupCard=(g,key,title)=><div className="card mb-3" key={key}><div className="card-body"><h5>{title}</h5><p className="mb-1">{g.direction} · {g.count} transactions · {money(g.total_amount)}</p><p className="small text-muted mb-1">{g.payees?.join(', ')} {g.first_date ? ` · ${g.first_date} – ${g.last_date}` : ''}</p><p className="mb-1">Suggested: {g.suggested_category || 'None'} {g.reason && `— ${g.reason}`}</p><CategoryAction direction={g.direction} suggested={g.suggested_category} busy={busy} onApply={c=>groupApply(g,c)} label="Apply group"/></div></div>;
    const rowCard=(r,spot)=><div className="card mb-2" key={r.id}><div className="card-body"><strong>{r.description}</strong><div>{r.date} · {r.transaction_type} · {money(r.amount)}</div><div className="small text-muted">{r.category || 'Uncategorized'} · {r.category_source || 'Unknown source'} · {r.reason || r.category_reason || ''}</div>{spot && <button className="btn btn-outline-success btn-sm mt-2" disabled={busy || !r.category} onClick={()=>run(()=>review.confirmSpot(r.id),x=>`Confirmed ${x.confirmed}; skipped ${x.skipped}.`)}>Confirm correct</button>}<CategoryAction direction={r.transaction_type} suggested={r.category} busy={busy} onApply={c=>run(()=>updateTransaction(r.id,{category:c}),()=> 'Category saved. Merchant learning may affect future predictions.')}/></div></div>;
    const pageControls=rows=><div className="d-flex gap-2 my-3"><button className="btn btn-outline-secondary" disabled={busy || offset===0} onClick={()=>setOffset(n=>Math.max(0,n-50))}>Previous</button><span className="align-self-center">Page {offset/50+1}</span><button className="btn btn-outline-secondary" disabled={busy || rows.length<50} onClick={()=>setOffset(n=>n+50)}>Next</button></div>;
    return <MainLayout><h2>Review Centre</h2><p className="text-muted">Review predictions, correct categories and improve merchant learning.</p><CategorizationReport revision={revision}/>
        <div className="d-flex flex-wrap gap-2 mb-3">{[['groups','Merchant groups'],['rows','Needs review'],['spot','Spot check'],['recat','Recategorize']].map(([id,label])=><button key={id} disabled={busy} className={`btn ${tab===id?'btn-primary':'btn-outline-primary'}`} onClick={()=>{setTab(id);setOffset(0);setPreview(null);setNotice('');}}>{label}</button>)}<button className="btn btn-outline-secondary" disabled={busy} onClick={()=>{setPreview(null);setRevision(n=>n+1);}}>Refresh</button></div>
        {error && <div role="alert" className="alert alert-danger">{error}</div>}{notice && <div role="status" className="alert alert-success">{notice}</div>}{busy && <p role="status">Working…</p>}
        {tab==='groups' && <><label>Sort groups <select className="form-select w-auto mb-3" value={sort} disabled={busy} onChange={e=>setSort(e.target.value)}><option value="count">Transaction count</option><option value="amount">Total amount</option></select></label>{data && <><p>{data.total_needing_review} needing review · {data.ungrouped} ungrouped</p>{data.groups.map(g=>groupCard(g,`g-${g.example_transaction_id}`,g.payee))}<h5>Same-day payment batches</h5>{data.batches.map((g,i)=>groupCard(g,`b-${i}`,`${g.date} · ${money(g.amount)} each`))}{!data.groups.length && !data.batches.length && <p>No groups available. Check individual transactions.</p>}</>}</>}
        {tab==='rows' && data && <>{data.length?data.map(r=>rowCard(r,false)):<p>No transactions on this page.</p>}{pageControls(data)}</>}
        {tab==='spot' && <><p>Sample of confident automatic answers. Confirm correct predictions or correct the category.</p><select aria-label="Prediction source" className="form-select w-auto mb-3" disabled={busy} value={source} onChange={e=>setSource(e.target.value)}><option value="">All eligible sources</option>{['memory','rule','dictionary'].map(s=><option key={s}>{s}</option>)}</select>{data && (data.length?data.map(r=>rowCard(r,true)):<p>No eligible sample.</p>)}</>}
        {tab==='recat' && <><p>Re-run categorization on unconfirmed transactions. User-confirmed categories are excluded. Preview first; applying recalculates against current data.</p><button className="btn btn-outline-primary" disabled={busy} onClick={()=>{setPreview(null);run(async()=>{const r=await review.recategorize(false);setPreview(r);return r;},()=> 'Preview ready.',false);}}>Preview changes</button>{preview && <div className="card mt-3"><div className="card-body"><p>Checked: {preview.checked} · Category changes: {preview.changed_category} · Became confident: {preview.became_confident} · Became unsure: {preview.became_unsure}</p>{preview.examples.map(r=><div key={r.id} className="border-bottom py-2">{r.description}: {r.from || 'None'} → {r.to}<small className="d-block text-muted">{r.reason}</small></div>)}<button className="btn btn-warning mt-3" disabled={busy} onClick={()=>{if(window.confirm('Re-run and save categorization for all unconfirmed transactions?')){setPreview(null);run(()=>review.recategorize(true),r=>`Applied to ${r.checked} transactions; ${r.changed_category} category changes.`);}}}>Apply recategorization</button></div></div>}</>}
        {!data && !error && tab!=='recat' && <p role="status">Loading review data…</p>}
    </MainLayout>;
}
