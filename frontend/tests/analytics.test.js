import test from 'node:test';
import assert from 'node:assert/strict';
import {validateAnalyticsRange, money, percent} from '../src/utils/analytics.js';
test('valid inclusive single day',()=>assert.equal(validateAnalyticsRange('2026-01-01','2026-01-01'),''));
test('reject reversed or missing dates',()=>{assert.ok(validateAnalyticsRange('2026-02-01','2026-01-01'));assert.ok(validateAnalyticsRange('','2026-01-01'));});
test('reject excessive range',()=>assert.ok(validateAnalyticsRange('2020-01-01','2026-01-01')));
test('format unavailable percentages without inventing zero',()=>{assert.equal(percent(null),'—');assert.equal(percent(0),'0.0%');assert.equal(money(null),'—');});
