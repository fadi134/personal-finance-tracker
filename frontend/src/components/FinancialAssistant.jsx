import {useEffect, useRef, useState} from 'react';
import {useLocation} from 'react-router-dom';
import {useAuth} from '../context/AuthContext';
import {askAssistant} from '../services/assistantService';
import {examples, questionPayload} from '../utils/assistant';
import {getApiError} from '../utils/apiError';
import '../styles/assistant.css';

export default function FinancialAssistant() {
    const {status, user} = useAuth();
    const {pathname} = useLocation();
    if (status !== 'authenticated' || ['/', '/login', '/register'].includes(pathname)) return null;
    return <Chat key={user?.id ?? user?.email ?? user?.username}/>;
}
function Chat() {
    const [open, setOpen] = useState(false);
    const [draft, setDraft] = useState('');
    const [messages, setMessages] = useState([]);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const pending = useRef(null);
    const input = useRef(null);
    const launcher = useRef(null);
    const end = useRef(null);
    useEffect(() => () => {pending.current?.abort(); pending.current = null;}, []);
    useEffect(() => {if (open) input.current?.focus();}, [open]);
    useEffect(() => {if (open) end.current?.scrollIntoView({block:'nearest'});}, [messages, busy, open]);
    function hide() {setOpen(false); requestAnimationFrame(() => launcher.current?.focus());}
    function clear() {pending.current?.abort(); pending.current = null; setBusy(false); setMessages([]); setDraft(''); setError('');}
    async function send(value) {
        if (pending.current) return;
        let question;
        try {question = questionPayload(value).question;} catch(e) {setError(e.message); return;}
        const controller = new AbortController(); pending.current = controller;
        setBusy(true); setError(''); setDraft('');
        setMessages(old => [...old, {question}]);
        try {
            const answer = await askAssistant(question, controller.signal);
            if (pending.current === controller) setMessages(old => [...old, answer]);
        } catch(e) {
            if (pending.current === controller) {setError(getApiError(e, 'Unable to get an answer. Please try again.')); setDraft(question);}
        } finally {if (pending.current === controller) {pending.current = null; setBusy(false);}}
    }
    const latest = messages.findLast(m => m.answer);
    const suggestions = latest?.suggestions?.length ? latest.suggestions : examples;
    return <aside className="mm-assistant" aria-label="Financial assistant">
        {open && <section className="mm-chat" aria-label="MoneyMate AI chat" onKeyDown={e => {if(e.key === 'Escape') hide();}}>
            <header className="mm-chat-header"><div><strong>MoneyMate AI</strong><small>Local financial assistant</small></div><button type="button" className="btn btn-sm btn-outline-light" onClick={clear}>Clear</button><button type="button" className="btn btn-sm btn-outline-light" aria-label="Minimize chat" onClick={hide}>−</button><button type="button" className="btn btn-sm btn-outline-light" aria-label="Close chat" onClick={() => {clear(); hide();}}>×</button></header>
            <div className="mm-chat-body" role="log" aria-live="polite" aria-relevant="additions text">
                <p className="mm-chat-note">Ask about recorded spending, budgets, forecasts or what-if scenarios. Each question is independent.</p>
                {messages.map((m,i) => <div key={i} className={'mm-bubble '+(m.question?'mm-user':'mm-bot')}><span className="visually-hidden">{m.question?'You: ':'Assistant: '}</span>{m.question || m.answer}{m.answer && <>{m.status && m.status !== 'answered' && <small className="d-block mt-2">{m.status.replaceAll('_',' ')}</small>}{(m.warnings.length > 0 || (m.evidence && Object.keys(m.evidence).length > 0)) && <details className="mt-2"><summary>Details and limitations</summary>{m.warnings.map((w,j)=><p key={j}>{w}</p>)}{m.evidence && <pre>{JSON.stringify(m.evidence,null,2)}</pre>}</details>}</>}</div>)}
                {busy && <p role="status">Checking your financial data…</p>}
                <div ref={end}/>
            </div>
            <div className="mm-suggestions" aria-label="Suggested questions">{suggestions.map((s,i)=><button key={i} type="button" disabled={busy} onClick={()=>{setDraft(s); input.current?.focus();}}>{s}</button>)}</div>
            {error && <div className="alert alert-danger m-2 py-1" role="alert">{error}</div>}
            <form className="mm-chat-form" onSubmit={e=>{e.preventDefault(); send(draft);}}><label className="visually-hidden" htmlFor="mm-question">Financial question</label><textarea id="mm-question" ref={input} rows={2} maxLength={500} value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Ask a financial question…"/><button type="submit" className="btn btn-primary" disabled={busy || !draft.trim()}>Send</button></form>
        </section>}
        <button ref={launcher} type="button" className="mm-launcher" aria-label={open?'Minimize financial assistant':'Open financial assistant'} aria-expanded={open} onClick={()=>open?hide():setOpen(true)}><svg width="29" height="29" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.8-4A8.5 8.5 0 1 1 21 11.5Z"/><path d="M8 11.5h.01m4 0h.01m4 0h.01" strokeWidth="3" strokeLinecap="round"/></svg></button>
    </aside>;
}
