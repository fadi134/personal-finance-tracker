import {useEffect,useRef,useState} from 'react';
import MainLayout from '../layouts/MainLayout';
import * as api from '../services/budgetService';
import {getApiError} from '../utils/apiError';
import {budgetPayload,historyLength,progressWidth,validMonth} from '../utils/budget';
const money = value => Number(value).toLocaleString('en-IN',{style:'currency',currency:'INR'});
const today = () => {const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}`;};
const status = {within_budget:['Within budget','success'],near_limit:['Near limit','warning'],limit_reached:['Limit reached','warning'],over_budget:['Over budget','danger']};
const blank = month => ({month,category:'Overall',amount:'',alert_threshold:80});
function BudgetCard({item,busy,onEdit,onDelete}){
    const [label,color]=status[item.status]||[item.status,'secondary'];
    return <div className="card h-100 shadow-sm"><div className="card-body">
        <div className="d-flex justify-content-between flex-wrap gap-2"><h5>{item.category}</h5><span className={`badge text-bg-${color} align-self-start`}>{label}</span></div>
        <p className="mb-1">{money(item.spent)} of {money(item.amount)}</p>
        <div className="progress mb-2" role="progressbar" aria-label={`${item.category} utilization`} aria-valuenow={progressWidth(item.used_percent)} aria-valuemin={0} aria-valuemax={100}><div className={`progress-bar bg-${color}`} style={{width:`${progressWidth(item.used_percent)}%`}}/></div>
        <p>{item.used_percent}% used · Alert at {item.alert_threshold}%</p>
        <p className="mb-1">Remaining: {money(item.remaining)}</p>{item.overspent>0&&<p className="text-danger">Overspent: {money(item.overspent)}</p>}
        {item.net_spent!==item.spent&&<p className="small text-muted">Net spending: {money(item.net_spent)}</p>}
        {onEdit&&<div className="d-flex gap-2 mt-3"><button className="btn btn-outline-primary btn-sm" disabled={busy} onClick={()=>onEdit(item)}>Edit</button><button className="btn btn-outline-danger btn-sm" disabled={busy} onClick={()=>onDelete(item)}>Delete</button></div>}
    </div></div>;
}
export default function Budgets(){
    const [month,setMonth]=useState(today),[report,setReport]=useState(null),[categories,setCategories]=useState([]),[categoryError,setCategoryError]=useState(''),[categoryRetry,setCategoryRetry]=useState(0);
    const [revision,setRevision]=useState(0),[loading,setLoading]=useState(true),[error,setError]=useState(''),[success,setSuccess]=useState('');
    const [form,setForm]=useState(null),[editing,setEditing]=useState(null),[formError,setFormError]=useState(''),[busy,setBusy]=useState(false);
    const lock=useRef(false);
    const [start,setStart]=useState(today),[end,setEnd]=useState(today),[history,setHistory]=useState(null),[historyError,setHistoryError]=useState(''),[historyBusy,setHistoryBusy]=useState(false);
    const historyLock=useRef(false);
    useEffect(()=>{let active=true;setCategories([]);setCategoryError('');api.getBudgetCategories().then(data=>{if(!Array.isArray(data)||!data.every(x=>typeof x==='string'))throw new Error();if(active)setCategories(data);}).catch(e=>{if(active)setCategoryError(getApiError(e,'Budget categories unavailable.'));});return()=>{active=false;};},[categoryRetry]);
    useEffect(()=>{let active=true;setLoading(true);setReport(null);setError('');if(!validMonth(month)){setLoading(false);setError('Choose a valid month.');return;}
        api.getBudgets(month).then(data=>{if(!Array.isArray(data?.budgets)||!Array.isArray(data?.alerts)||data.month!==month)throw new Error();if(active)setReport(data);}).catch(e=>{if(active)setError(getApiError(e,'Unable to load budgets.'));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[month,revision]);
    const open=item=>{setEditing(item?.id??null);setForm(item?{...item,amount:String(item.amount)}:blank(month));setFormError('');setSuccess('');};
    const change=e=>setForm(prev=>({...prev,[e.target.name]:e.target.value}));
    const mutate=async(action,message,onError)=>{if(lock.current)return;lock.current=true;setBusy(true);setSuccess('');try{await action();setForm(null);setEditing(null);setSuccess(message);setHistory(null);setRevision(n=>n+1);}catch(e){onError(getApiError(e,'Budget operation failed.'));}finally{lock.current=false;setBusy(false);}};
    const save=e=>{e.preventDefault();setFormError('');let data;try{data=budgetPayload(form,editing!==null);if(editing===null&&!categories.includes(data.category))throw new Error('Choose an available category.');}catch(e){setFormError(e.message);return;}mutate(()=>editing===null?api.createBudget(data):api.updateBudget(editing,data),'Budget saved.',setFormError);};
    const remove=item=>{if(!lock.current&&window.confirm(`Delete the ${item.category} budget for ${item.month}?`))mutate(()=>api.deleteBudget(item.id),'Budget deleted.',setError);};
    const loadHistory=async e=>{e.preventDefault();if(historyLock.current)return;setHistoryError('');setHistory(null);const count=historyLength(start,end);if(count<1||count>36){setHistoryError('Choose a range of 1–36 calendar months.');return;}historyLock.current=true;setHistoryBusy(true);try{const data=await api.getBudgetHistory(start,end);if(!Array.isArray(data?.months))throw new Error();setHistory(data);}catch(e){setHistoryError(getApiError(e,'Unable to load budget history.'));}finally{historyLock.current=false;setHistoryBusy(false);}};
    return <MainLayout><div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><h2>Budgets</h2><button className="btn btn-primary" disabled={busy||historyBusy||!!form||!categories.length||!validMonth(month)} onClick={()=>open(null)}>+ Add Budget</button></div>
        <p className="text-muted">Set monthly spending limits. Overall and category budgets overlap; they are not added together.</p>
        {success&&<div className="alert alert-success" role="status">{success}</div>}
        {categoryError&&<div className="alert alert-warning">{categoryError} <button className="btn btn-link" onClick={()=>setCategoryRetry(n=>n+1)}>Retry</button></div>}
        <div className="d-flex align-items-end gap-2 mb-3"><label>Budget month<input type="month" className="form-control" min="1900-01" max="9998-12" value={month} disabled={busy||!!form} onChange={e=>{setMonth(e.target.value);setSuccess('');}}/></label><button className="btn btn-outline-secondary" disabled={busy||loading} onClick={()=>setRevision(n=>n+1)}>Refresh</button></div>
        {error&&<div className="alert alert-danger" role="alert">{error}</div>}
        {form&&<form className="card card-body mb-4" onSubmit={save}><h4>{editing===null?'Create budget':'Edit budget'}</h4>{formError&&<div className="alert alert-danger" role="alert">{formError}</div>}
            <fieldset disabled={busy}><div className="row g-3"><label className="col-md-3">Month<input className="form-control" value={form.month} readOnly/></label><label className="col-md-3">Category<select className="form-select" name="category" value={form.category} onChange={change} disabled={editing!==null} required>{(editing!==null?[form.category]:categories).map(c=><option key={c}>{c}</option>)}</select></label><label className="col-md-3">Limit (₹)<input className="form-control" type="number" min="0.01" max="9999999999.99" step="0.01" name="amount" value={form.amount} onChange={change} required/></label><label className="col-md-3">Alert threshold (%)<input className="form-control" type="number" min="1" max="100" step="1" name="alert_threshold" value={form.alert_threshold} onChange={change} required/></label></div><div className="d-flex gap-2 mt-3"><button className="btn btn-primary" type="submit">{busy?'Saving…':'Save budget'}</button><button type="button" className="btn btn-secondary" onClick={()=>setForm(null)}>Cancel</button></div></fieldset></form>}
        {loading?<p role="status">Loading budgets…</p>:report&&report.month===month&&<><div className="card card-body mb-3"><h5>Monthly net spending</h5><h3>{money(report.total_net_spending)}</h3><span>{report.alerts.length} budget alerts</span></div>{!report.budgets.length?<p>No budgets for this month. Add a budget to begin.</p>:<div className="row g-3">{report.budgets.map(item=><div className="col-md-6 col-xl-4" key={item.id}><BudgetCard item={item} busy={busy||!!form||historyBusy} onEdit={open} onDelete={remove}/></div>)}</div>}</>}
        <section className="mt-5"><h3>Budget history</h3><form className="d-flex flex-wrap gap-3 align-items-end mb-3" onSubmit={loadHistory}><label>Start month<input type="month" className="form-control" value={start} disabled={historyBusy} onChange={e=>{setStart(e.target.value);setHistory(null);}} required/></label><label>End month<input type="month" className="form-control" value={end} disabled={historyBusy} onChange={e=>{setEnd(e.target.value);setHistory(null);}} required/></label><button className="btn btn-outline-primary" disabled={historyBusy||busy||!!form}>{historyBusy?'Loading…':'Load history'}</button></form>{historyError&&<div className="alert alert-danger">{historyError}</div>}{history?.months.map(m=><details key={m.month} className="border rounded p-3 mb-2"><summary>{m.month} — Net spending {money(m.total_net_spending)} · {m.alerts.length} alerts</summary><div className="row g-3 mt-1">{m.budgets.length?m.budgets.map(item=><div className="col-md-6" key={item.id}><BudgetCard item={item}/></div>):<p>No budgets.</p>}</div></details>)}</section>
    </MainLayout>;
}
