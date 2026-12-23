import { useEffect, useState } from 'react';
import MainLayout from '../layouts/MainLayout';
import { getAdvancedAnalytics } from '../services/analyticsService';
import { validateAnalyticsRange, money, percent } from '../utils/analytics';
import { ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';

const localDate = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const today = new Date();
const initial = {start_date:localDate(new Date(today.getFullYear(),today.getMonth(),1)),end_date:localDate(today),granularity:'day',limit:10};
function Panel({title,children}) { return <section className="card border-0 shadow-sm rounded-4 mb-4"><div className="card-body"><h5 className="fw-bold mb-3">{title}</h5>{children}</div></section>; }
function DataTable({rows, columns}) { return rows.length ? <div className="table-responsive"><table className="table align-middle"><thead><tr>{columns.map(([key,label])=><th key={key}>{label}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={row.id ?? i}>{columns.map(([key,,format])=><td key={key}>{format ? format(row[key]) : row[key] ?? '—'}</td>)}</tr>)}</tbody></table></div> : <p className="text-muted">No records for this section.</p>; }
const categoryColumns = [['category','Category'],['amount','Amount',money]];
const recurringColumns = [['merchant','Merchant'],['category','Category'],['typical_amount','Typical payment',money],['observed_payments','Observed payments'],['last_payment_date','Last payment'],['cadence','Cadence']];
export default function Analytics() {
    const [draft,setDraft]=useState(initial), [query,setQuery]=useState(initial);
    const [data,setData]=useState(null), [loading,setLoading]=useState(true), [error,setError]=useState(''), [validation,setValidation]=useState(''), [retry,setRetry]=useState(0);
    useEffect(()=>{
        const controller=new AbortController();
        setLoading(true); setError(''); setData(null);
        getAdvancedAnalytics(query,controller.signal).then(result=>{if(!controller.signal.aborted)setData(result);}).catch(err=>{if(!controller.signal.aborted)setError(typeof err.response?.data?.detail==='string'?err.response.data.detail:'Unable to load analytics.');}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
        return ()=>controller.abort();
    },[query,retry]);
    const change=e=>setDraft(old=>({...old,[e.target.name]:e.target.name==='limit'?Number(e.target.value):e.target.value}));
    const submit=e=>{e.preventDefault(); const message=validateAnalyticsRange(draft.start_date,draft.end_date);setValidation(message);if(!message)setQuery({...draft});};
    const summary=data?.summary;
    return <MainLayout><h2 className="fw-bold">Financial Analytics</h2><p className="text-muted">Explore recorded income, net spending and cash flow.</p>
        <Panel title="Analysis period"><form onSubmit={submit} className="row g-3 align-items-end">
            {['start_date','end_date'].map((name,i)=><div className="col-md-3" key={name}><label className="form-label" htmlFor={name}>{i?'End date':'Start date'}</label><input id={name} name={name} type="date" required className="form-control" value={draft[name]} onChange={change}/></div>)}
            <div className="col-md-2"><label htmlFor="grain" className="form-label">Group by</label><select id="grain" name="granularity" className="form-select" value={draft.granularity} onChange={change}>{['day','week','month','year'].map(x=><option key={x}>{x}</option>)}</select></div>
            <div className="col-md-2"><label htmlFor="limit" className="form-label">Top results</label><input id="limit" name="limit" type="number" min="1" max="50" required className="form-control" value={draft.limit} onChange={change}/></div><div className="col-md-2"><button className="btn btn-primary w-100" type="submit">Apply</button></div>
        </form>{validation&&<p className="text-danger mt-2" role="alert">{validation}</p>}</Panel>
        {loading&&<p role="status">Loading analytics…</p>}{error&&<div className="alert alert-danger" role="alert">{error} <button className="btn btn-sm btn-outline-danger" onClick={()=>setRetry(n=>n+1)}>Retry</button></div>}
        {data&&summary&&<><p className="text-muted">{data.period.start_date} to {data.period.end_date} · {summary.total_transactions} transactions. Transfers excluded from financial totals; shared reimbursements offset expenses.</p>
        <div className="row g-3 mb-4">{[['total_income','Net income'],['total_expense','Net expense'],['net_cash_flow','Net cash flow'],['savings_rate','Savings rate']].map(([key,label])=><div className="col-sm-6 col-xl-3" key={key}><div className="card border-0 shadow-sm h-100"><div className="card-body"><small>{label}</small><h4>{key==='savings_rate'?percent(summary[key]):money(summary[key])}</h4></div></div></div>)}</div>
        {!summary.total_transactions&&<div className="alert alert-info">No transactions in the selected period. Recurring candidates may still reflect earlier activity.</div>}
        <Panel title="Comparison with preceding equal-length period"><p className="text-muted">{data.previous_period.start_date} to {data.previous_period.end_date}. Percentage change is unavailable for non-positive prior values.</p><DataTable rows={Object.entries(data.comparison).map(([key,v])=>({metric:key.replaceAll('_',' '),previous:data.previous_summary[key],current:summary[key],...v}))} columns={[[ 'metric','Metric'],['previous','Previous',money],['current','Current',money],['change','Change',money],['change_pct','Change %',percent]]}/></Panel>
        <Panel title="Income, expense and cash flow trends"><ResponsiveContainer width="100%" height={320}><LineChart data={data.timeline}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="period_start" minTickGap={30}/><YAxis/><Tooltip formatter={money}/><Legend/><Line dataKey="total_income" name="Net income" stroke="#198754" dot={false}/><Line dataKey="total_expense" name="Net expense" stroke="#dc3545" dot={false}/><Line dataKey="net_cash_flow" name="Cash flow" stroke="#2563eb" dot={false}/></LineChart></ResponsiveContainer></Panel>
        <div className="row"><div className="col-lg-6"><Panel title="Expense categories"><DataTable rows={data.categories.expenses} columns={categoryColumns}/></Panel></div><div className="col-lg-6"><Panel title="Income categories"><DataTable rows={data.categories.income} columns={categoryColumns}/></Panel></div></div>
        <Panel title="Daily net spending"><ResponsiveContainer width="100%" height={260}><BarChart data={data.heatmap}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="date" minTickGap={35}/><YAxis/><Tooltip formatter={money}/><Bar dataKey="expense" name="Net expense" fill="#2563eb"/></BarChart></ResponsiveContainer></Panel>
        <Panel title="Cash flow details"><DataTable rows={[['gross_inflow','Gross inflow'],['gross_outflow','Gross outflow'],['shared_reimbursements','Shared reimbursements'],['transfers_in','Transfers in (excluded)'],['transfers_out','Transfers out (excluded)']].map(([key,label])=>({label,amount:summary[key]}))} columns={[[ 'label','Metric'],['amount','Amount',money]]}/></Panel>
        <Panel title="Top merchants (gross outgoing spending)"><p className="text-muted">{data.merchants.distinct_merchants} identified merchants; {data.merchants.unidentified_count} unidentified payments ({money(data.merchants.unidentified_amount)}).</p><DataTable rows={data.merchants.items} columns={[[ 'merchant','Merchant'],['count','Payments'],['amount','Amount',money]]}/></Panel>
        <Panel title="Largest expenses"><DataTable rows={data.top_expenses} columns={[[ 'date','Date'],['description','Description'],['payee','Payee'],['category','Category'],['amount','Amount',money]]}/></Panel>
        <Panel title="Possible recurring expenses"><p className="text-muted">Heuristic candidates, not confirmed obligations. Evidence window: {data.recurring_lookback.start_date} to {data.recurring_lookback.end_date}.</p><DataTable rows={data.recurring_expenses} columns={recurringColumns}/></Panel>
        <Panel title="Possible subscriptions"><p className="text-muted">Detected from recurring payment patterns and subscription keywords; not confirmed subscriptions.</p><DataTable rows={data.possible_subscriptions} columns={recurringColumns}/></Panel>
        </>}
    </MainLayout>;
}
