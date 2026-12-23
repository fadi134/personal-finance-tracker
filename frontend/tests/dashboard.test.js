import test from 'node:test';
import assert from 'node:assert/strict';
import {dashboardInsights} from '../src/utils/dashboard.js';
test('missing sources do not invent alerts',()=>assert.deepEqual(dashboardInsights(),[]));
test('negative cash flow and baseline are separate alerts',()=>assert.equal(dashboardInsights({current_month:{net_cash_flow:-1},baseline:{monthly_surplus:-2}}).length,2));
test('budget and review alerts use backend counts',()=>assert.deepEqual(dashboardInsights(null,{alerts:[{}]},{needs_review:{count:2}}),['1 budget(s) have reached their alert threshold.','2 transactions need category review.']));
test('zero and unavailable baseline do not trigger warnings',()=>assert.deepEqual(dashboardInsights({current_month:{net_cash_flow:0},baseline:{monthly_surplus:null}}),[]));
