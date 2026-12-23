export const validMonth = value => /^\d{4}-(0[1-9]|1[0-2])$/.test(value) && Number(value.slice(0,4)) >= 1900 && Number(value.slice(0,4)) <= 9998;
export function historyLength(start,end){
    if(!validMonth(start)||!validMonth(end)) return 0;
    return (Number(end.slice(0,4))-Number(start.slice(0,4)))*12+Number(end.slice(5))-Number(start.slice(5))+1;
}
export function budgetPayload(form, editing=false){
    const amount=String(form.amount).trim(), threshold=Number(form.alert_threshold);
    if(!/^\d{1,10}(\.\d{1,2})?$/.test(amount)||Number(amount)<=0) throw new Error('Enter a positive amount with up to 10 whole digits and 2 decimal places.');
    if(!Number.isInteger(threshold)||threshold<1||threshold>100) throw new Error('Alert threshold must be an integer from 1 to 100.');
    const data={amount,alert_threshold:threshold};
    if(!editing){if(!validMonth(form.month)||!form.category) throw new Error('Choose a valid month and category.'); Object.assign(data,{month:form.month,category:form.category});}
    return data;
}
export const progressWidth = value => Math.max(0,Math.min(100,Number(value)||0));
