import test from 'node:test';
import assert from 'node:assert/strict';
import {budgetPayload,historyLength,progressWidth} from '../src/utils/budget.js';
const form={month:'2026-12',category:'Overall',amount:'100.25',alert_threshold:'80'};
test('create budget contract',()=>assert.deepEqual(budgetPayload(form),{month:'2026-12',category:'Overall',amount:'100.25',alert_threshold:80}));
test('patch excludes immutable fields',()=>assert.deepEqual(budgetPayload(form,true),{amount:'100.25',alert_threshold:80}));
test('invalid limits and thresholds',()=>{for(const amount of ['0','-1','1.234','10000000000'])assert.throws(()=>budgetPayload({...form,amount}));assert.throws(()=>budgetPayload({...form,alert_threshold:101}));});
test('inclusive history and invalid month',()=>{assert.equal(historyLength('2024-01','2026-12'),36);assert.equal(historyLength('2026-13','2026-12'),0);});
test('visual progress clamps overspending',()=>assert.equal(progressWidth(150),100));
