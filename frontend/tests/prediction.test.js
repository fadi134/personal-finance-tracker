import {test} from 'node:test';
import assert from 'node:assert/strict';
import {predictionSeries,modelLabel} from '../src/utils/prediction.js';
test('separates historical and forecast values, preserving signed amounts',()=>assert.deepEqual(predictionSeries({history:[{month:'2026-11',net_expense:-10}],forecasts:[{month:'2027-01',predicted_net_expense:0}]}),[{month:'2026-11',actual:-10},{month:'2027-01',forecast:0}]));
test('does not invent missing forecasts',()=>assert.deepEqual(predictionSeries({history:[],forecasts:[]}),[]));
test('labels absent model explicitly',()=>assert.equal(modelLabel(null),'Not available'));
