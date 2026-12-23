import {useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import MainLayout from '../layouts/MainLayout';
import {uploadPDF,uploadCSV} from '../services/importService';
import {classifyImportError,isOcrPreview} from '../utils/importError';
import {validateFile,importSummary} from '../utils/importResult';

export default function Import(){
    const [type,setType]=useState('pdf');
    const [bank,setBank]=useState('sbi');
    const [file,setFile]=useState(null);
    const [password,setPassword]=useState('');
    const [busy,setBusy]=useState(false);
    const [error,setError]=useState('');
    const [details,setDetails]=useState([]);
    const [canSkip,setCanSkip]=useState(false);
    const [preview,setPreview]=useState(null);
    const [verified,setVerified]=useState(false);
    const [result,setResult]=useState(null);
    const [retry,setRetry]=useState(null);
    const lock=useRef(false);
    const input=useRef(null);
    function reset(){setRetry(null);setError('');setDetails([]);setCanSkip(false);setPreview(null);setVerified(false);setResult(null);}
    async function submit({skip=false,confirm=false,retryApproved=false}={}){
        if(lock.current)return;
        const invalid=validateFile(file,type); if(invalid){setError(invalid);return;}
        if(confirm && (!verified || !preview?.ocr_preview_token))return;
        if(skip && ((!canSkip && !retryApproved) || !window.confirm('Import valid CSV rows and skip invalid rows?')))return;
        lock.current=true;setRetry(null);setBusy(true);setError('');setDetails([]);setCanSkip(false);setResult(null);
        try{
            const data=type==='pdf'?await uploadPDF(file,bank,password,confirm?preview.ocr_preview_token:''):await uploadCSV(file,skip);
            if(data.confirmation_required){
                if(!isOcrPreview(data))throw new Error('Invalid OCR preview');
                setPreview(data);setVerified(false);
            }else{
                if(type==='pdf' && data.confirmation_required!==false) throw new Error('Missing PDF confirmation status');
                setResult({...data,counts:importSummary(data,type)});setPreview(null);setVerified(false);setPassword('');setFile(null);if(input.current)input.current.value='';
            }
        }catch(e){
            const d=e.response?.data?.detail;
            const failure=classifyImportError(e,confirm);
            setError(failure.message);
            setDetails(failure.details);
            if(failure.refreshPreview){
                setPreview(null);setVerified(false);
                setError(failure.message+' Request a fresh preview and verify it again.');
                setRetry({refresh:true});
            }else if(failure.databaseBusy || failure.ocrUnavailable){
                setRetry({skip,confirm});
            }
            setCanSkip(type==='csv' && !skip && e.response?.status===422 && typeof d?.message==='string' && d.message.includes('skip_invalid=true'));
            if(confirm && !failure.databaseBusy && !failure.ocrUnavailable){setPreview(null);setVerified(false);}
        }finally{lock.current=false;setBusy(false);}
    }
    const messages=(items)=>Array.isArray(items)&&items.length>0&&<ul className="mb-0">{items.map((v,i)=><li key={i}>{String(v)}</li>)}</ul>;
    return <MainLayout><h2>Import bank statement</h2><p className="text-muted">Upload a PDF or CSV. Transactions are categorized and duplicate checks are performed by the backend.</p>
        <form className="card p-4 mb-4" onSubmit={e=>{e.preventDefault();submit();}}>
            <fieldset disabled={busy || !!preview}>
                <label className="form-label d-block">File format<select className="form-select" value={type} onChange={e=>{reset();setType(e.target.value);setFile(null);setPassword('');if(input.current)input.current.value='';}}><option value="pdf">PDF statement</option><option value="csv">CSV statement</option></select></label>
                {type==='pdf'?<><label className="form-label d-block">Bank<select className="form-select" value={bank} onChange={e=>{reset();setBank(e.target.value);}}><option value="sbi">State Bank of India</option><option value="canara">Canara Bank</option><option value="federal">Federal Bank</option></select></label><label className="form-label d-block">PDF password (if required)<input type="password" autoComplete="off" className="form-control" value={password} onChange={e=>{reset();setPassword(e.target.value);}}/></label></>:<p className="small">CSV headers: date, description, amount, transaction_type (Income or Expense). Debit and credit columns are also supported. Maximum 5,000 rows.</p>}
                <label className="form-label d-block">Statement file<input ref={input} type="file" className="form-control" accept={type==='pdf'?'.pdf':'.csv'} onChange={e=>{reset();setFile(e.target.files?.[0]||null);}}/></label>
                <p className="small text-muted">Maximum {type==='pdf'?10:5} MB. CSV and text PDF uploads import directly; scanned PDFs may require OCR confirmation.</p>
                <button className="btn btn-primary" disabled={!file || busy}> {busy?'Processing…':'Upload statement'}</button>
            </fieldset>
        </form>
        {busy&&<p role="status">Processing statement. Please wait.</p>}
        {error&&<div className="alert alert-danger" role="alert">{error}{messages(details)}{retry&&<div><button type="button" className="btn btn-outline-primary mt-2" disabled={busy || (retry.confirm && !verified)} onClick={()=>{if(retry.skip){submit({skip:true,retryApproved:true});}else submit({confirm:!!retry.confirm});}}>{retry.refresh?'Request fresh preview':'Retry import'}</button></div>}{canSkip&&<button className="btn btn-outline-danger mt-2" disabled={busy} onClick={()=>submit({skip:true})}>Import valid rows only</button>}</div>}
        {preview&&<section className="card p-3 mb-4"><h4>Verify scanned statement</h4><p>{preview.message} OCR pages: {preview.ocr_pages?.join(', ')}. Parsed: {preview.parsed}. Nothing imported yet.</p>{messages(preview.warnings)}<div className="table-responsive"><table className="table table-sm"><thead><tr>{['Date','Original description','Type','Amount','Balance','Reference','Warnings'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{preview.transactions.map((r,i)=><tr key={i}><td>{r.date}</td><td>{r.raw_description||r.description}</td><td>{r.transaction_type}</td><td>{r.amount}</td><td>{r.balance??'—'}</td><td>{r.external_ref??'—'}</td><td>{r.warnings?.join('; ')}</td></tr>)}</tbody></table></div><label className="mb-3"><input type="checkbox" checked={verified} disabled={busy} onChange={e=>setVerified(e.target.checked)}/> I checked every extracted transaction against the original statement.</label><div className="d-flex gap-2"><button className="btn btn-primary" disabled={!verified||busy} onClick={()=>submit({confirm:true})}>Confirm import</button><button className="btn btn-outline-secondary" disabled={busy} onClick={()=>{reset();setPassword('');setFile(null);if(input.current)input.current.value='';}}>Discard preview</button></div></section>}
        {result&&<section className="card p-3"><h4>Import completed</h4><p>{result.message||result.filename} {result.extraction_method&&` · ${result.extraction_method} extraction`}</p><div className="row g-2">{Object.entries(result.counts).filter(([,v])=>v!=null).map(([k,v])=><div className="col-6 col-md-4" key={k}><div className="border rounded p-3"><strong className="fs-4">{v}</strong><div className="text-capitalize">{k==='review'?'Needs review':k==='merged'?'Merged with manual':k}</div></div></div>)}</div>{messages(result.warnings)}{messages(result.errors)}<div className="d-flex gap-2 mt-3"><Link className="btn btn-outline-primary" to="/transactions">Transactions</Link><Link className="btn btn-primary" to="/review">Review Centre</Link></div></section>}
    </MainLayout>;
}
