import test from 'node:test';
import assert from 'node:assert/strict';
import { transactionPayload } from '../src/utils/transactionPayload.js';
const form = {date:'2026-12-20',description:'Rent',amount:'12.50',transaction_type:'Expense',category:'',source:'Manual',notes:''};
test('automatic creation sends null category',()=>assert.equal(transactionPayload(form).category,null));
test('amount is numeric',()=>assert.equal(transactionPayload(form).amount,12.5));
test('unchanged category is not reconfirmed',()=>{const original={...form,category:'Housing & Rent',amount:12.5,notes:null};assert.deepEqual(transactionPayload({...original,notes:'note'},original),{notes:'note'});});
test('changed category is included',()=>{const original={...form,category:'Groceries',amount:12.5,notes:null};assert.deepEqual(transactionPayload({...original,category:'Housing & Rent'},original),{category:'Housing & Rent'});});
