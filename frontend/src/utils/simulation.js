export const initialSimulation = {months:'6',starting_savings:'',monthly_income_override:'',monthly_expense_override:'',income_change_percent:'0',extra_monthly_expense:'0',one_time_expense:'0',one_time_month:'1',savings_goal:''};
export function simulationPayload(form, changes, categories) {
    const payload = {};
    for (const key of ['months','one_time_month']) {
        const n = Number(form[key]);
        if (!Number.isInteger(n) || n<1 || n>12) throw Error('Choose a month between 1 and 12.');
        payload[key]=n;
    }
    for (const key of ['starting_savings','monthly_income_override','monthly_expense_override','extra_monthly_expense','one_time_expense','savings_goal']) {
        const value=String(form[key]??'').trim();
        if (!value) {payload[key]=['extra_monthly_expense','one_time_expense'].includes(key)?'0':null;continue;}
        if (!/^\d{1,10}(\.\d{1,2})?$/.test(value)) throw Error('Money must be non-negative, with up to 10 whole digits and 2 decimal places.');
        payload[key]=value;
    }
    const pct = value => {const s=String(value).trim();if (!/^-?\d+(\.\d{1,2})?$/.test(s)||Number(s)<-100||Number(s)>1000) throw Error('Percentage changes must be between -100 and 1000, with up to 2 decimal places.');return s;};
    payload.income_change_percent=pct(form.income_change_percent||'0');
    payload.category_change_percent=Object.fromEntries(Object.entries(changes).filter(([,v])=>String(v).trim()!==''&&Number(v)!==0).map(([k,v])=>{if (!categories.includes(k)) throw Error('Choose a category with positive forecast spending.');return [k,pct(v)];}));
    if (Object.keys(payload.category_change_percent).length>21) throw Error('Use at most 21 category adjustments.');
    if (payload.monthly_expense_override!==null&&Object.keys(payload.category_change_percent).length) throw Error('Remove category adjustments or the total expense override.');
    if (Number(payload.one_time_expense)>0&&payload.one_time_month>payload.months) throw Error('One-time expense must fall within the simulation horizon.');
    return payload;
}
