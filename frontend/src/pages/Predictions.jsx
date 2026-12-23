import {useEffect,useState} from 'react';
import MainLayout from '../layouts/MainLayout';
import {getExpensePrediction} from '../services/predictionService';
import {getApiError} from '../utils/apiError';
import {money} from '../utils/analytics';
import {predictionSeries,modelLabel} from '../utils/prediction';
import {ResponsiveContainer,BarChart,Bar,XAxis,YAxis,Tooltip,Legend,CartesianGrid} from 'recharts';

function Panel({title,children}) {return <section className="card border-0 shadow-sm rounded-4 mb-4"><div className="card-body"><h5 className="fw-bold">{title}</h5>{children}</div></section>;}
export default function Predictions(){
    const [months,setMonths]=useState(3), [retry,setRetry]=useState(0);
    const [result,setResult]=useState(null);
    useEffect(()=>{
        const controller=new AbortController();
        getExpensePrediction(months,controller.signal).then(data=>{if(!controller.signal.aborted)setResult({months,retry,data});}).catch(err=>{if(!controller.signal.aborted)setResult({months,retry,error:getApiError(err,'Unable to load forecast.')});});
        return ()=>controller.abort();
    },[months,retry]);
    const current=result?.months===months&&result?.retry===retry?result:null;
    const data=current?.data;
    return <MainLayout><h2 className="fw-bold">Expense Prediction</h2><p className="text-muted">Estimated net spending for the next full calendar months, based on recorded history.</p>
        <Panel title="Forecast settings"><div className="row g-3 align-items-end"><div className="col-sm-6"><label htmlFor="horizon" className="form-label">Forecast horizon</label><select id="horizon" className="form-select" value={months} onChange={e=>setMonths(Number(e.target.value))}>{[1,2,3].map(n=><option key={n} value={n}>{n} {n===1?'month':'months'}</option>)}</select></div><div className="col-sm-6"><button className="btn btn-outline-primary" onClick={()=>setRetry(n=>n+1)}>Refresh forecast</button></div></div></Panel>
        {!current&&<p role="status">Loading forecast…</p>}{current?.error&&<div role="alert" className="alert alert-danger">{current.error} <button className="btn btn-sm btn-outline-danger" onClick={()=>setRetry(n=>n+1)}>Retry</button></div>}
        {data&&<><p className="text-muted">As of {data.as_of} · {data.history_months} usable historical months · Minimum {data.minimum_history_months} required</p>
        {data.status!=='ready'&&<div className="alert alert-info">{data.reason||'Forecast unavailable.'}</div>}
        <Panel title="Current month"><p>{data.current_month.month} · Recorded net expense: <strong>{money(data.current_month.net_expense)}</strong></p><p>Historical full-month baseline: {money(data.current_month.baseline_net_expense)}</p>{data.current_month.actual_above_baseline&&<div className="alert alert-warning">Recorded spending already exceeds the historical baseline.</div>}<small className="text-muted">Baseline is not a month-end projection.</small></Panel>
        <Panel title="Recorded history and forecast">{data.history.length||data.forecasts.length?<ResponsiveContainer width="100%" height={300}><BarChart data={predictionSeries(data)}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="month"/><YAxis/><Tooltip formatter={money}/><Legend/><Bar dataKey="actual" name="Historical net expense" fill="#2563eb"/><Bar dataKey="forecast" name="Estimated net expense" fill="#198754"/></BarChart></ResponsiveContainer>:<p>No usable historical months.</p>}<div className="table-responsive"><table className="table"><thead><tr><th>Month</th><th>Gross expense</th><th>Shared reimbursements</th><th>Net expense</th><th>Transactions</th></tr></thead><tbody>{data.history.map(row=><tr key={row.month}><td>{row.month}</td><td>{money(row.gross_expense)}</td><td>{money(row.shared_reimbursements)}</td><td>{money(row.net_expense)}</td><td>{row.transaction_count}</td></tr>)}</tbody></table></div>{data.first_observed_month_excluded&&<small>Excluded first observed month: {data.first_observed_month_excluded}</small>}</Panel>
        {data.status==='ready'&&<><Panel title="Monthly and category forecasts"><div className="row g-3">{data.forecasts.map(row=><div className="col-lg-4" key={row.month}><div className="border rounded p-3 h-100"><h6>{row.month}</h6><h4>{money(row.predicted_net_expense)}</h4><div className="table-responsive"><table className="table table-sm"><thead><tr><th>Category</th><th>Net amount</th></tr></thead><tbody>{row.categories.map(cat=><tr key={cat.category}><td>{cat.category}</td><td>{money(cat.amount)}</td></tr>)}</tbody></table></div></div></div>)}</div></Panel>
        <Panel title="Forecast method and historical evaluation"><p>Selected method: <strong>{modelLabel(data.model)}</strong></p>{data.evaluation?.status==='evaluated'?<><p>Holdout mean absolute error: {money(data.evaluation.holdout_mae)} · Last-month baseline error: {money(data.evaluation.baseline_holdout_mae)} · Holdout months: {data.evaluation.holdout_months}</p><p>Model selection errors ({data.evaluation.selection_months} months):</p><ul>{Object.entries(data.evaluation.selection_mae).map(([name,value])=><li key={name}>{modelLabel(name)}: {money(value)}</li>)}</ul></>:<p>Not enough history for separate model evaluation. Minimum {data.evaluation?.minimum_months} months.</p>}<small>Historical error is not a confidence interval or guarantee of future accuracy.</small></Panel></>}
        <Panel title="Forecast limitations"><ul className="mb-0">{data.warnings.map(warning=><li key={warning}>{warning}</li>)}</ul></Panel></>}
    </MainLayout>;
}
