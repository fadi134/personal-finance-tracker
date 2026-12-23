import test from 'node:test';
import assert from 'node:assert/strict';
import { confidenceLabel } from '../src/utils/categoryConfidence.js';
test('formats confidence fraction', () => assert.equal(confidenceLabel(.825), '83%'));
test('preserves zero confidence', () => assert.equal(confidenceLabel(0), '0%'));
test('rejects missing and invalid confidence', () => { for (const value of [null, undefined, NaN, -1, 2, '0.5']) assert.equal(confidenceLabel(value), 'Unknown'); });
