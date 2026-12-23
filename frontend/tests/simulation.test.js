import test from 'node:test';
import assert from 'node:assert/strict';
import {initialSimulation,simulationPayload} from '../src/utils/simulation.js';
test('blank assumptions preserve unknown savings and baseline',()=>{const p=simulationPayload(initialSimulation,{},[]);assert.equal(p.starting_savings,null);assert.equal(p.monthly_income_override,null);assert.equal(p.months,6);});
test('explicit zero is preserved',()=>assert.equal(simulationPayload({...initialSimulation,starting_savings:'0'}, {}, []).starting_savings,'0'));
test('category changes validated',()=>{assert.deepEqual(simulationPayload(initialSimulation,{Food:'-20'},['Food']).category_change_percent,{Food:'-20'});assert.throws(()=>simulationPayload(initialSimulation,{Food:'-101'},['Food']));assert.throws(()=>simulationPayload(initialSimulation,{Food:'10'},[]));});
test('expense override cannot combine with category changes',()=>assert.throws(()=>simulationPayload({...initialSimulation,monthly_expense_override:'0'},{Food:'10'},['Food'])));
test('one-time expense within horizon',()=>assert.throws(()=>simulationPayload({...initialSimulation,one_time_expense:'100',one_time_month:'7'}, {}, [])));
test('invalid money rejected',()=>assert.throws(()=>simulationPayload({...initialSimulation,starting_savings:'1.001'}, {}, [])));
